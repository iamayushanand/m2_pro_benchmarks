import Foundation
import Metal

let metalSource = """
#include <metal_stdlib>
using namespace metal;

struct Params {
    uint num_vec4;     // number of float4 elements in the working set (power of 2 or arbitrary)
    uint iters;        // number of passes over the working set per launch
    uint stride_threads; // total threads in the grid
};

kernel void read_bandwidth(
    device const float4 *data [[buffer(0)]],
    device float *sink [[buffer(1)]],
    constant Params &p [[buffer(2)]],
    uint gid [[thread_position_in_grid]])
{
    uint n = p.num_vec4;
    uint stride = p.stride_threads;

    float4 acc0 = float4(0.0f);
    float4 acc1 = float4(0.0f);
    float4 acc2 = float4(0.0f);
    float4 acc3 = float4(0.0f);

    for (uint it = 0; it < p.iters; ++it) {
        uint i = gid;
        // 4x unrolled grid-stride streaming reads
        for (; i + 3 * stride < n; i += 4 * stride) {
            acc0 += data[i];
            acc1 += data[i + stride];
            acc2 += data[i + 2 * stride];
            acc3 += data[i + 3 * stride];
        }
        for (; i < n; i += stride) {
            acc0 += data[i];
        }
    }

    float4 total = (acc0 + acc1) + (acc2 + acc3);
    sink[gid] = total.x + total.y + total.z + total.w;
}
"""

struct Params {
    var num_vec4: UInt32
    var iters: UInt32
    var stride_threads: UInt32
}

guard let device = MTLCreateSystemDefaultDevice() else {
    fputs("Error: No Metal device found.\n", stderr)
    exit(1)
}

guard let queue = device.makeCommandQueue() else {
    fputs("Error: Could not create command queue.\n", stderr)
    exit(1)
}

let library: MTLLibrary
do {
    library = try device.makeLibrary(source: metalSource, options: nil)
} catch {
    fputs("Error compiling Metal shader: \(error)\n", stderr)
    exit(1)
}

guard let fn = library.makeFunction(name: "read_bandwidth") else {
    fputs("Error: Kernel function not found.\n", stderr)
    exit(1)
}

let pso: MTLComputePipelineState
do {
    pso = try device.makeComputePipelineState(function: fn)
} catch {
    fputs("Error creating pipeline state: \(error)\n", stderr)
    exit(1)
}

print("Device: \(device.name)")
print("threadExecutionWidth: \(pso.threadExecutionWidth), maxTotalThreadsPerThreadgroup: \(pso.maxTotalThreadsPerThreadgroup)")

// Sweep sizes from 8 KiB to 256 MiB with extra resolution around LLC (~1-2 MiB) and SLC (~8 MiB)
let sizesKiB: [Int] = [
    8, 16, 32, 64, 128, 192, 256, 384, 512, 768,
    1024, 1280, 1536, 2048, 3072, 4096, 6144,
    8192, 10240, 12288, 16384, 24576, 32768,
    65536, 131072, 262144
]

let maxBytes = (sizesKiB.last! * 1024)
guard let dataBuf = device.makeBuffer(length: maxBytes, options: .storageModeShared) else {
    fputs("Error: Failed to allocate \(maxBytes) bytes.\n", stderr)
    exit(1)
}

// Fill with non-zero values so macOS faults real physical memory pages
let ptr = dataBuf.contents().bindMemory(to: Float.self, capacity: maxBytes / 4)
let countFloats = maxBytes / 4
for i in stride(from: 0, to: countFloats, by: 1024) {
    ptr[i] = Float((i % 97) + 1) * 0.001
}
// Also populate first 4 MiB densely so small-buffer reads have varied data
for i in 0..<min(countFloats, 1_048_576) {
    ptr[i] = Float((i % 251) + 1) * 0.001
}

let tgSize = 256
// Keep enough threads active to saturate all 10 M2 GPU cores
let maxThreads = 65536
guard let sinkBuf = device.makeBuffer(length: maxThreads * MemoryLayout<Float>.stride, options: .storageModeShared) else {
    fputs("Error: Failed to allocate sink buffer.\n", stderr)
    exit(1)
}

func runOnce(bufBytes: Int, targetBytes: Int) -> (gbps: Double, ms: Double) {
    let numVec4 = bufBytes / 16
    // Choose thread count <= numVec4 (rounded down to multiple of tgSize, min tgSize)
    let rawThreads = min(maxThreads, max(tgSize, (numVec4 / tgSize) * tgSize))
    let gridThreads = max(tgSize, (rawThreads / tgSize) * tgSize)
    let iters = max(1, targetBytes / bufBytes)

    var params = Params(
        num_vec4: UInt32(numVec4),
        iters: UInt32(iters),
        stride_threads: UInt32(gridThreads)
    )

    guard let cmdBuf = queue.makeCommandBuffer(),
          let enc = cmdBuf.makeComputeCommandEncoder() else {
        fatalError("Failed to create command buffer/encoder")
    }

    enc.setComputePipelineState(pso)
    enc.setBuffer(dataBuf, offset: 0, index: 0)
    enc.setBuffer(sinkBuf, offset: 0, index: 1)
    enc.setBytes(&params, length: MemoryLayout<Params>.stride, index: 2)

    let tgCount = MTLSize(width: gridThreads / tgSize, height: 1, depth: 1)
    let tgDims = MTLSize(width: tgSize, height: 1, depth: 1)
    enc.dispatchThreadgroups(tgCount, threadsPerThreadgroup: tgDims)
    enc.endEncoding()

    cmdBuf.commit()
    cmdBuf.waitUntilCompleted()

    let elapsed = cmdBuf.gpuEndTime - cmdBuf.gpuStartTime
    let totalBytes = Double(bufBytes) * Double(iters)
    let gbps = (totalBytes / 1e9) / elapsed
    return (gbps, elapsed * 1000.0)
}

// Warmup passes to ramp DVFS to peak frequency (1398 MHz on M2)
for _ in 0..<4 {
    _ = runOnce(bufBytes: 64 * 1024 * 1024, targetBytes: 512 * 1024 * 1024)
}

var csvLines = ["size_kib,size_bytes,bandwidth_gbps,gpu_time_ms"]

print("")
print(String(format: "%10s | %12s | %10s", "Size", "Bandwidth", "GPU Time"))
print(String(repeating: "-", count: 40))

let targetBytes = 1024 * 1024 * 1024 // 1 GiB read per timed launch
let trials = 5

for kib in sizesKiB {
    let bytes = kib * 1024
    // 1 warmup at this size to prime cache
    _ = runOnce(bufBytes: bytes, targetBytes: min(targetBytes, max(bytes, 128 * 1024 * 1024)))

    var runs: [(gbps: Double, ms: Double)] = []
    for _ in 0..<trials {
        runs.append(runOnce(bufBytes: bytes, targetBytes: targetBytes))
    }
    runs.sort { $0.gbps < $1.gbps }
    let median = runs[trials / 2]

    let label = kib >= 1024 ? String(format: "%g MiB", Double(kib) / 1024.0) : "\(kib) KiB"
    print(String(format: "%10s | %8.2f GB/s | %7.2f ms", (label as NSString).utf8String!, median.gbps, median.ms))
    csvLines.append(String(format: "%d,%d,%.3f,%.3f", kib, bytes, median.gbps, median.ms))
}

let fm = FileManager.default
try? fm.createDirectory(atPath: "results", withIntermediateDirectories: true)
let outPath = "results/cache_bandwidth.csv"
try csvLines.joined(separator: "\n").appending("\n").write(toFile: outPath, atomically: true, encoding: .utf8)
print("\nSaved results to \(outPath)")
