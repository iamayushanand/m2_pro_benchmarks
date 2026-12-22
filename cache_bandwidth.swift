import Foundation
import Metal

let metalSource = """
#include <metal_stdlib>
using namespace metal;

struct Params {
    uint num_vec4;       // number of float4 elements in the working set
    uint iters;          // number of passes per thread over its assigned chunk
    uint stride_threads; // total threads in the grid
    uint mask;           // non-zero if num_vec4 is a power of 2 (for fast wrap on small buffers)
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

    if (n >= 4 * stride) {
        // Large working set: each thread streams across the buffer with grid-stride
        for (uint it = 0; it < p.iters; ++it) {
            uint i = gid;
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
    } else if (p.mask != 0) {
        // Small power-of-2 working set: fast bitmask wrap, zero branches in hot loop
        uint m = p.mask;
        uint idx = gid & m;
        for (uint it = 0; it < p.iters; ++it) {
            acc0 += data[idx];
            acc1 += data[(idx + 32) & m];
            acc2 += data[(idx + 64) & m];
            acc3 += data[(idx + 96) & m];
            idx = (idx + 128) & m;
        }
    } else {
        // Small non-power-of-2 working set
        uint idx = gid % n;
        for (uint it = 0; it < p.iters; ++it) {
            acc0 += data[idx];
            idx += 32; if (idx >= n) idx -= n;
            acc1 += data[idx];
            idx += 32; if (idx >= n) idx -= n;
            acc2 += data[idx];
            idx += 32; if (idx >= n) idx -= n;
            acc3 += data[idx];
            idx += 32; if (idx >= n) idx -= n;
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
    var mask: UInt32
}

guard let device = MTLCreateSystemDefaultDevice() else {
    fputs("Error: No Metal device found. Make sure you compiled with -framework CoreGraphics.\n", stderr)
    exit(1)
}

guard let queue = device.makeCommandQueue() else {
    fputs("Error: Could not create command queue.\n", stderr)
    exit(1)
}

let library = try device.makeLibrary(source: metalSource, options: nil)
guard let fn = library.makeFunction(name: "read_bandwidth") else {
    fputs("Error: Kernel function not found.\n", stderr)
    exit(1)
}
let pso = try device.makeComputePipelineState(function: fn)

print("Device: \(device.name)")
print("threadExecutionWidth: \(pso.threadExecutionWidth), maxTotalThreadsPerThreadgroup: \(pso.maxTotalThreadsPerThreadgroup)")

let sizesKiB: [Int] = [
    4, 8, 12, 16, 24, 32, 64, 128, 256, 512, 768,
    1024, 1280, 1536, 1792, 2048, 2560, 3072, 4096,
    5120, 6144, 7168, 7680, 8192, 8704, 9216, 10240,
    12288, 14336, 16384, 24576, 32768, 49152,
    65536, 98304, 131072, 196608, 262144
]

let maxBytes = sizesKiB.last! * 1024
guard let dataBuf = device.makeBuffer(length: maxBytes, options: .storageModeShared) else {
    fputs("Error: Failed to allocate \(maxBytes) bytes.\n", stderr)
    exit(1)
}

// Fill entire buffer with incompressible pseudo-random bits (xorshift32)
// so Apple Silicon hardware lossless cache/DRAM compression cannot skew results
let u32Ptr = dataBuf.contents().bindMemory(to: UInt32.self, capacity: maxBytes / 4)
var rng: UInt32 = 0x12345678
for i in 0..<(maxBytes / 4) {
    rng ^= rng << 13
    rng ^= rng >> 17
    rng ^= rng << 5
    // Keep exponent in a safe normal float range [0.5, 1.0) so sums never overflow/NaN
    u32Ptr[i] = (rng & 0x007FFFFF) | 0x3F000000
}

let tgSize = 256
let gridThreads = 32768 // 128 threadgroups -> saturates all 10 M2 GPU cores at every buffer size
guard let sinkBuf = device.makeBuffer(length: gridThreads * MemoryLayout<Float>.stride, options: .storageModeShared) else {
    fputs("Error: Failed to allocate sink buffer.\n", stderr)
    exit(1)
}

func runOnce(bufBytes: Int, targetBytes: Int) -> (gbps: Double, ms: Double) {
    let numVec4 = bufBytes / 16
    let isPow2 = (numVec4 & (numVec4 - 1)) == 0
    let mask: UInt32 = isPow2 ? UInt32(numVec4 - 1) : 0

    let iters: Int
    let actualTotalBytes: Double
    if numVec4 >= 4 * gridThreads {
        iters = max(1, targetBytes / bufBytes)
        actualTotalBytes = Double(bufBytes) * Double(iters)
    } else {
        // Each iteration in the small-buffer branch reads 4 float4s (64 bytes) per thread
        let bytesPerIter = gridThreads * 64
        iters = max(1, targetBytes / bytesPerIter)
        actualTotalBytes = Double(bytesPerIter) * Double(iters)
    }

    var params = Params(
        num_vec4: UInt32(numVec4),
        iters: UInt32(iters),
        stride_threads: UInt32(gridThreads),
        mask: mask
    )

    guard let cmdBuf = queue.makeCommandBuffer(),
          let enc = cmdBuf.makeComputeCommandEncoder() else {
        fatalError("Failed to create command buffer/encoder")
    }

    enc.setComputePipelineState(pso)
    enc.setBuffer(dataBuf, offset: 0, index: 0)
    enc.setBuffer(sinkBuf, offset: 0, index: 1)
    enc.setBytes(&params, length: MemoryLayout<Params>.stride, index: 2)

    enc.dispatchThreadgroups(
        MTLSize(width: gridThreads / tgSize, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(width: tgSize, height: 1, depth: 1)
    )
    enc.endEncoding()

    cmdBuf.commit()
    cmdBuf.waitUntilCompleted()

    let elapsed = cmdBuf.gpuEndTime - cmdBuf.gpuStartTime
    let gbps = (actualTotalBytes / 1e9) / elapsed
    return (gbps, elapsed * 1000.0)
}

// Warmup passes to ramp DVFS to peak frequency (1398 MHz on M2)
for _ in 0..<4 {
    _ = runOnce(bufBytes: 64 * 1024 * 1024, targetBytes: 512 * 1024 * 1024)
}

var csvLines = ["size_kib,size_bytes,bandwidth_gbps,gpu_time_ms"]

print("")
print("      Size |    Bandwidth |   GPU Time")
print(String(repeating: "-", count: 40))

let targetBytes = 1024 * 1024 * 1024 // 1 GiB read per timed launch
let trials = 5

for kib in sizesKiB {
    let bytes = kib * 1024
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
