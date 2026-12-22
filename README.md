# m2_pro_benchmarks

Microbenchmarks for measuring **Apple M2 GPU memory hierarchy** (L1, GPU LLC/L2, System Level Cache / SLC, and Unified Memory DRAM) on a MacBook Pro (Apple M2, 10-core GPU, 8 GB unified memory).

## What's included

- **`cache_bandwidth.swift`** — Sweeps working-set sizes from **4 KiB to 256 MiB** using vectorized `float4` streaming reads across all 10 GPU cores to measure **read bandwidth (GB/s)** across L1, GPU LLC, SLC, and Unified DRAM.
- **`cache_latency.swift`** — Single-thread random **pointer-chasing** benchmark (128-byte cache-line stride, Sattolo random cycle, 8× unrolled dependent loads) sweeping **2 KiB to 128 MiB** to measure raw **load latency (ns)** across every cache tier.
- **`plot.py` / `plot_latency.py`** — Zero-dependency Python scripts that render `results/cache_bandwidth.svg` and `results/cache_latency.svg`.

## How to run

```bash
# 1. Cache & DRAM Bandwidth Sweep
swiftc -O -framework CoreGraphics cache_bandwidth.swift -o cache_bandwidth
./cache_bandwidth
python3 plot.py

# 2. Cache & DRAM Pointer-Chasing Latency Sweep
swiftc -O -framework CoreGraphics cache_latency.swift -o cache_latency
./cache_latency
python3 plot_latency.py
```

### Notes
- The benchmark runs a warmup pass first so Apple Silicon DVFS ramps the GPU up to peak clock (`1398 MHz` on M2).
- The buffer is initialized with non-zero floats so macOS faults real physical pages instead of deduplicating zero pages.
- For best results, close heavy GPU apps while running.
