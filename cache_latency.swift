import Foundation
import Metal

let metalSource = """
#include <metal_stdlib>
using namespace metal;

// Short all-core burst to keep M2 GPU DVFS pinned at peak frequency (1398 MHz)
kernel void warmup_dvfs(
    device float *buf [[buffer(0)]],
    uint gid [[thread_position_in_grid]])
{
    float v = buf[gid & 65535];
    for (uint i = 0; i < 2048; ++i) {
        v = fma(v, 1.00001f, 0.00001f);
    }
    buf[gid & 65535] = v;
}

// Single-thread pointer chasing: defeats prefetcher, ILP, and SIMD occupancy
kernel void pointer_chase(
    device const uint *next [[buffer(0)]],
    device uint *sink [[buffer(1)]],
    constant uint &iters [[buffer(2)]])
{
    uint idx = 0;
    for (uint i = 0; i < iters; ++i) {
        // 8x unrolled dependent loads to amortize loop-branch overhead
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
        idx = next[idx];
    }
    sink[0] = idx;
}
"""

guard let device = MTLCreateSystemDefaultDevice() else {
    fputs("Error: No Metal device found. Compile with -framework CoreGraphics.\n", stderr)
    exit(1)
}
guard let queue = device.makeCommandQueue() else {
    fputs("Error: Could not create command queue.\n", stderr)
    exit(1)
}

let library = try device.makeLibrary(source: metalSource, options: nil)
let warmupPSO = try device.makeComputePipelineState(function: library.makeFunction(name: "warmup_dvfs")!)
let chasePSO = try device.makeComputePipelineState(function: library.makeFunction(name: "pointer_chase")!)

print("Device: \(device.name)")

let sizesKiB: [Int] = [
    2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 256, 512, 768,
    1024, 1280, 1536, 1792, 2048, 3072, 4096, 6144,
    8192, 10240, 12288, 16384, 24576, 32768, 65536, 131072
]

let maxBytes = sizesKiB.last! * 1024
let lineBytes = 128 // Apple Silicon cache-line size
let strideU32 = lineBytes / 4 // 32 uint32 elements per cache line

guard let chaseBuf = device.makeBuffer(length: maxBytes, options: .storageModeShared),
      let sinkBuf = device.makeBuffer(length: 64, options: .storageModeShared),
      let warmBuf = device.makeBuffer(length: 65536 * 4, options: .storageModeShared) else {
    fputs("Error: Failed to allocate buffers.\n", stderr)
    exit(1)
}

// Deterministic fast RNG (xorshift64*)
struct FastRNG {
    var state: UInt64 = 0x9E3779B97F4A7C15
    mutating func next() -> UInt64 {
        state ^= state >> 12
        state ^= state << 25
        state ^= state >> 27
        return state &* 0x2545F4914F6CDD1D
    }
}

// Build a single random cyclic permutation (Sattolo's algorithm) across all 128B cache lines in [0, bufBytes)
func buildRandomCycle(bufBytes: Int) {
    let nLines = bufBytes / lineBytes
    var perm = Array(0..<nLines)
    var rng = FastRNG()
    if nLines > 1 {
        for i in stride(from: nLines - 1, through: 1, by: -1) {
            let j = Int(rng.next() % UInt64(i)) // 0 ..< i guarantees a single full cycle
            perm.swapAt(i, j)
        }
    }
    let ptr = chaseBuf.contents().bindMemory(to: UInt32.self, capacity: maxBytes / 4)
    for i in 0..<nLines {
        ptr[i * strideU32] = UInt32(perm[i] * strideU32)
    }
}

func runWarmup() {
    guard let cb = queue.makeCommandBuffer(),
          let enc = cb.makeComputeCommandEncoder() else { return }
    enc.setComputePipelineState(warmupPSO)
    enc.setBuffer(warmBuf, offset: 0, index: 0)
    enc.dispatchThreadgroups(MTLSize(width: 256, height: 1, depth: 1),
                             threadsPerThreadgroup: MTLSize(width: 256, height: 1, depth: 1))
    enc.endEncoding()
    cb.commit()
    cb.waitUntilCompleted()
}

func runChase(iters: UInt32) -> (nsPerHop: Double, ms: Double) {
    var it = iters
    guard let cb = queue.makeCommandBuffer(),
          let enc = cb.makeComputeCommandEncoder() else {
        fatalError("Failed to create command buffer")
    }
    enc.setComputePipelineState(chasePSO)
    enc.setBuffer(chaseBuf, offset: 0, index: 0)
    enc.setBuffer(sinkBuf, offset: 0, index: 1)
    enc.setBytes(&it, length: MemoryLayout<UInt32>.stride, index: 2)
    // Exactly 1 threadgroup x 1 thread
    enc.dispatchThreadgroups(MTLSize(width: 1, height: 1, depth: 1),
                             threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
    enc.endEncoding()
    cb.commit()
    cb.waitUntilCompleted()

    let elapsedSec = cb.gpuEndTime - cb.gpuStartTime
    let totalHops = Double(iters) * 8.0
    let nsPerHop = (elapsedSec * 1e9) / totalHops
    return (nsPerHop, elapsedSec * 1000.0)
}

// Ramp DVFS up to peak clock
for _ in 0..<4 { runWarmup() }

var csvLines = ["size_kib,size_bytes,latency_ns,gpu_time_ms"]

print("")
print("      Size |    Latency |   ~Cycles @1.4GHz |  GPU Time")
print(String(repeating: "-", count: 58))

let trials = 5
for kib in sizesKiB {
    let bytes = kib * 1024
    buildRandomCycle(bufBytes: bytes)

    // Keep each GPU run around 3-12 ms so it's long enough to ignore launch overhead but short enough to keep DVFS hot
    let iters: UInt32
    if kib <= 64 {
        iters = 32_768       // 262,144 hops
    } else if kib <= 8192 {
        iters = 16_384       // 131,072 hops
    } else {
        iters = 8_192        // 65,536 hops
    }

    // Prime cache + DVFS
    runWarmup()
    _ = runChase(iters: max(1024, iters / 4))

    var runs: [(nsPerHop: Double, ms: Double)] = []
    for _ in 0..<trials {
        runWarmup()
        runs.append(runChase(iters: iters))
    }
    runs.sort { $0.nsPerHop < $1.nsPerHop }
    let median = runs[trials / 2]
    let cycles = median.nsPerHop * 1.398

    let label = kib >= 1024 ? String(format: "%g MiB", Double(kib) / 1024.0) : "\(kib) KiB"
    print(String(format: "%10s | %7.2f ns | %11.1f cyc   | %6.2f ms",
                 (label as NSString).utf8String!, median.nsPerHop, cycles, median.ms))
    csvLines.append(String(format: "%d,%d,%.3f,%.3f", kib, bytes, median.nsPerHop, median.ms))
}

try? FileManager.default.createDirectory(atPath: "results", withIntermediateDirectories: true)
let outPath = "results/cache_latency.csv"
try csvLines.joined(separator: "\n").appending("\n").write(toFile: outPath, atomically: true, encoding: .utf8)
print("\nSaved results to \(outPath)")
