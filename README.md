# m2_pro_benchmarks

Microbenchmarks for measuring **Apple M2 GPU memory hierarchy** (L1, GPU LLC/L2, System Level Cache / SLC, and Unified Memory DRAM) on a MacBook Pro (Apple M2, 10-core GPU, 8 GB unified memory).

## What's included

- **`cache_bandwidth.swift`** — A self-contained Swift + Metal compute benchmark that sweeps working-set buffer sizes from **8 KiB to 256 MiB** using vectorized `float4` streaming reads. Each run loops inside the GPU kernel over the same working set so the buffer stays hot in whichever cache tier it fits, timed with hardware `MTLCommandBuffer.gpuStartTime` / `gpuEndTime` timestamps. Bandwidth cliffs reveal the effective **L1**, **GPU LLC**, **SLC**, and **DRAM** capacities and throughputs.
- **`plot.py`** — Zero-dependency Python script that turns `results/cache_bandwidth.csv` into a clean SVG chart (`results/cache_bandwidth.svg`).

## How to run

```bash
# 1. Compile the Metal benchmark (CoreGraphics is required for Metal CLI device discovery on macOS)
swiftc -O -framework CoreGraphics cache_bandwidth.swift -o cache_bandwidth

# 2. Run the cache/bandwidth sweep (writes results/cache_bandwidth.csv)
./cache_bandwidth

# 3. Generate the bandwidth vs. working-set graph (writes results/cache_bandwidth.svg)
python3 plot.py
```

### Notes
- The benchmark runs a warmup pass first so Apple Silicon DVFS ramps the GPU up to peak clock (`1398 MHz` on M2).
- The buffer is initialized with non-zero floats so macOS faults real physical pages instead of deduplicating zero pages.
- For best results, close heavy GPU apps while running.
