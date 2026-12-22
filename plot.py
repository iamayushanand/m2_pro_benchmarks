import csv
import math
from pathlib import Path

CSV_PATH = Path("results/cache_bandwidth.csv")
OUT_SVG = Path("results/cache_bandwidth.svg")

rows = []
with CSV_PATH.open() as f:
    for r in csv.DictReader(f):
        rows.append((int(r["size_kib"]), float(r["bandwidth_gbps"])))

W, H = 920, 480
ML, MR, MT, MB = 78, 36, 56, 68
PW = W - ML - MR
PH = H - MT - MB

min_log = math.log2(rows[0][0])
max_log = math.log2(rows[-1][0])
max_bw = max(bw for _, bw in rows)
# Round y-axis ceiling nicely
y_step = 200 if max_bw > 800 else (100 if max_bw > 400 else 50)
y_max = math.ceil((max_bw * 1.12) / y_step) * y_step

def x_pos(kib: float) -> float:
    return ML + ((math.log2(kib) - min_log) / (max_log - min_log)) * PW

def y_pos(bw: float) -> float:
    return MT + PH - (bw / y_max) * PH

# Reference x ticks (powers of 2 from 8 KiB to 256 MiB)
x_ticks = [
    (8, "8K"), (32, "32K"), (128, "128K"), (512, "512K"),
    (1024, "1M"), (2048, "2M"), (4096, "4M"), (8192, "8M"),
    (16384, "16M"), (32768, "32M"), (65536, "64M"), (262144, "256M")
]

parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Apple M2 GPU Memory Read Bandwidth vs Working Set Size">
<style>
  :root {{
    --bg: #ffffff;
    --grid: #e5e7eb;
    --axis: #94a3b8;
    --text: #1c1b19;
    --muted: #64748b;
    --accent: #1f4e8c;
    --accent-fill: rgba(31, 78, 140, 0.10);
    --dram-line: #b45309;
  }}
  .bg {{ fill: var(--bg); }}
  .title {{ font: 600 16px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--text); }}
  .subtitle {{ font: 400 12px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--muted); }}
  .axis-lbl {{ font: 500 12px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--text); text-anchor: middle; }}
  .tick {{ font: 400 11px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); }}
  .grid {{ stroke: var(--grid); stroke-width: 1; }}
  .axis {{ stroke: var(--axis); stroke-width: 1.2; }}
  .line {{ fill: none; stroke: var(--accent); stroke-width: 2.4; stroke-linejoin: round; stroke-linecap: round; }}
  .area {{ fill: var(--accent-fill); }}
  .dot {{ fill: #ffffff; stroke: var(--accent); stroke-width: 2; }}
  .ref-line {{ stroke: var(--dram-line); stroke-width: 1.2; stroke-dasharray: 5 4; opacity: 0.75; }}
  .ref-txt {{ font: 500 10.5px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--dram-line); }}
  .anno {{ font: 600 10.5px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--accent); text-anchor: middle; }}
  .anno-val {{ font: 500 10px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); text-anchor: middle; }}
</style>
<rect x="0" y="0" width="{W}" height="{H}" rx="8" class="bg" />
<text x="{ML}" y="28" class="title">Apple M2 GPU Read Bandwidth vs. Working-Set Size</text>
<text x="{ML}" y="45" class="subtitle">10-core M2 GPU · Vectorized float4 streaming reads · Median of 5 runs (GPU hardware timestamps)</text>
''']

# Horizontal grid lines & Y ticks
y_val = 0
while y_val <= y_max:
    yy = y_pos(y_val)
    parts.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+PW}" y2="{yy:.1f}" class="grid" />')
    parts.append(f'<text x="{ML-10}" y="{yy+4:.1f}" class="tick" text-anchor="end">{int(y_val)}</text>')
    y_val += y_step

# Vertical grid lines & X ticks
for kib, lbl in x_ticks:
    xx = x_pos(kib)
    parts.append(f'<line x1="{xx:.1f}" y1="{MT}" x2="{xx:.1f}" y2="{MT+PH}" class="grid" />')
    parts.append(f'<text x="{xx:.1f}" y="{MT+PH+20}" class="tick" text-anchor="middle">{lbl}</text>')

# Theoretical 100 GB/s DRAM reference line
y_100 = y_pos(100.0)
parts.append(f'<line x1="{ML}" y1="{y_100:.1f}" x2="{ML+PW}" y2="{y_100:.1f}" class="ref-line" />')
parts.append(f'<text x="{ML + 8}" y="{y_100 - 6:.1f}" class="ref-txt" text-anchor="start">100 GB/s theoretical DRAM peak</text>')

# Axes
parts.append(f'<line x1="{ML}" y1="{MT}" x2="{ML}" y2="{MT+PH}" class="axis" />')
parts.append(f'<line x1="{ML}" y1="{MT+PH}" x2="{ML+PW}" y2="{MT+PH}" class="axis" />')

# Axis labels
parts.append(f'<text x="{ML + PW/2:.1f}" y="{H - 16}" class="axis-lbl">Working-Set Size (log₂ scale)</text>')
parts.append(f'<text x="22" y="{MT + PH/2:.1f}" class="axis-lbl" transform="rotate(-90 22 {MT + PH/2:.1f})">Read Bandwidth (GB/s)</text>')

# Area & Line path
pts = [(x_pos(k), y_pos(bw)) for k, bw in rows]
line_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
area_d = line_d + f" L {pts[-1][0]:.1f} {MT+PH:.1f} L {pts[0][0]:.1f} {MT+PH:.1f} Z"
parts.append(f'<path d="{area_d}" class="area" />')
parts.append(f'<path d="{line_d}" class="line" />')

# Data points
for (k, bw), (x, y) in zip(rows, pts):
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" class="dot"><title>{k} KiB: {bw:.1f} GB/s</title></circle>')

# Region annotations based on measured values
bw_map = dict(rows)
l1_bw = bw_map.get(8, max_bw)
llc_bw = bw_map.get(512, 655.0)
slc_bw = bw_map.get(4096, 605.0)
dram_bw = bw_map.get(262144, rows[-1][1])

# Vertical dashed guide at 8 MiB SLC cliff
x_8m = x_pos(8192)
parts.append(f'<line x1="{x_8m:.1f}" y1="{MT}" x2="{x_8m:.1f}" y2="{MT+PH}" stroke="#1f4e8c" stroke-width="1.2" stroke-dasharray="4 4" opacity="0.5" />')
parts.append(f'<text x="{x_8m + 8:.1f}" y="{MT + 18}" class="anno" style="text-anchor: start;">8 MiB SLC cliff</text>')

parts.append(f'<text x="{x_pos(16):.1f}" y="{y_pos(l1_bw) - 24:.1f}" class="anno">L1 (~16 KiB)</text>')
parts.append(f'<text x="{x_pos(16):.1f}" y="{y_pos(l1_bw) - 10:.1f}" class="anno-val">~{l1_bw:.0f} GB/s</text>')

parts.append(f'<text x="{x_pos(512):.1f}" y="{y_pos(llc_bw) - 34:.1f}" class="anno">GPU LLC (~1.5 MiB)</text>')
parts.append(f'<text x="{x_pos(512):.1f}" y="{y_pos(llc_bw) - 20:.1f}" class="anno-val">~{llc_bw:.0f} GB/s</text>')

parts.append(f'<text x="{x_pos(4096):.1f}" y="{y_pos(slc_bw) - 34:.1f}" class="anno">SLC (8 MiB)</text>')
parts.append(f'<text x="{x_pos(4096):.1f}" y="{y_pos(slc_bw) - 20:.1f}" class="anno-val">~{slc_bw:.0f} GB/s</text>')

parts.append(f'<text x="{x_pos(131072):.1f}" y="{y_pos(dram_bw) - 42:.1f}" class="anno">Unified DRAM</text>')
parts.append(f'<text x="{x_pos(131072):.1f}" y="{y_pos(dram_bw) - 28:.1f}" class="anno-val">~{dram_bw:.0f} GB/s</text>')

parts.append('</svg>')

OUT_SVG.write_text("\n".join(parts), encoding="utf-8")
print(f"Saved chart to {OUT_SVG}")
