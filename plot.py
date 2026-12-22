import csv
import math
from pathlib import Path

CSV_PATH = Path("results/cache_bandwidth.csv")
OUT_SVG = Path("results/cache_bandwidth.svg")

rows = []
with CSV_PATH.open() as f:
    for r in csv.DictReader(f):
        rows.append((int(r["size_kib"]), float(r["bandwidth_gbps"])))  # (KiB, GB/s)

W, H = 900, 500
ML, MR, MT, MB = 76, 32, 66, 66
PW = W - ML - MR
PH = H - MT - MB

# Log2 X-axis: 4 KiB to 256 MiB (262,144 KiB)
X_MIN_LOG = math.log2(rows[0][0])
X_MAX_LOG = math.log2(rows[-1][0])

# Log2 Y-axis: 50 GB/s to 2000 GB/s (so L1, LLC, SLC, and DRAM all get clear vertical separation)
Y_MIN_LOG = math.log2(50.0)
Y_MAX_LOG = math.log2(2000.0)

def xp(kib: float) -> float:
    return ML + ((math.log2(kib) - X_MIN_LOG) / (X_MAX_LOG - X_MIN_LOG)) * PW

def yp(bw: float) -> float:
    clamped = max(50.0, min(2000.0, bw))
    return MT + PH - ((math.log2(clamped) - Y_MIN_LOG) / (Y_MAX_LOG - Y_MIN_LOG)) * PH

x_ticks = [
    (4, "4K"), (16, "16K"), (64, "64K"), (256, "256K"),
    (1024, "1M"), (2048, "2M"), (8192, "8M"),
    (32768, "32M"), (131072, "128M"), (262144, "256M")
]
y_ticks = [50, 100, 200, 400, 800, 1600]

parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Apple M2 GPU Memory Hierarchy Bandwidth (Log-Log Scale)">
<style>
  :root {{
    --bg: #ffffff;
    --grid: #e5e7eb;
    --axis: #94a3b8;
    --text: #1c1b19;
    --muted: #64748b;
    --accent: #1f4e8c;
    --accent-fill: rgba(31, 78, 140, 0.09);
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
  .dot {{ fill: #ffffff; stroke: var(--accent); stroke-width: 1.9; }}
  .ref-line {{ stroke: var(--dram-line); stroke-width: 1.3; stroke-dasharray: 5 4; opacity: 0.85; }}
  .ref-txt {{ font: 500 10.5px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--dram-line); }}
  .zone-title {{ font: 600 11.5px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; text-anchor: middle; }}
  .zone-sub {{ font: 500 10px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); text-anchor: middle; }}
</style>
<rect x="0" y="0" width="{W}" height="{H}" rx="8" class="bg" />
<text x="{ML}" y="28" class="title">Apple M2 GPU Memory Hierarchy: Read Bandwidth vs. Working-Set Size</text>
<text x="{ML}" y="46" class="subtitle">10-core Apple M2 · Vectorized float4 reads · Log–Log scale (median of 5 GPU-timed runs)</text>
''']

# 4 shaded vertical hardware-tier zones
zones = [
    (4, 16, "rgba(245, 158, 11, 0.08)", "#b45309", "L1 Cache", "≤ 16 KiB"),
    (16, 1792, "rgba(16, 185, 129, 0.07)", "#047857", "GPU LLC (L2)", "~1.75 MiB"),
    (1792, 8192, "rgba(59, 130, 246, 0.07)", "#1f4e8c", "SLC", "8 MiB"),
    (8192, 262144, "rgba(100, 116, 139, 0.05)", "#475569", "Unified DRAM", "> 8 MiB"),
]
for k0, k1, fill, color, ztitle, zsub in zones:
    x0, x1 = xp(k0), xp(k1)
    parts.append(f'<rect x="{x0:.1f}" y="{MT}" width="{x1 - x0:.1f}" height="{PH}" fill="{fill}" />')
    cx = (x0 + x1) / 2.0
    parts.append(f'<text x="{cx:.1f}" y="{MT + 20}" class="zone-title" style="fill: {color};">{ztitle}</text>')
    parts.append(f'<text x="{cx:.1f}" y="{MT + 35}" class="zone-sub">{zsub}</text>')

# Dashed vertical tier boundaries at 16 KiB, 1.75 MiB, 8 MiB
for kb, col in [(16, "#b45309"), (1792, "#059669"), (8192, "#1f4e8c")]:
    xx = xp(kb)
    parts.append(f'<line x1="{xx:.1f}" y1="{MT}" x2="{xx:.1f}" y2="{MT+PH}" stroke="{col}" stroke-width="1.15" stroke-dasharray="4 3" opacity="0.55" />')

# Horizontal grid & Y ticks
for yv in y_ticks:
    yy = yp(yv)
    parts.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+PW}" y2="{yy:.1f}" class="grid" />')
    parts.append(f'<text x="{ML - 10}" y="{yy + 4:.1f}" class="tick" text-anchor="end">{yv}</text>')

# Vertical grid & X ticks
for kib, lbl in x_ticks:
    xx = xp(kib)
    parts.append(f'<line x1="{xx:.1f}" y1="{MT}" x2="{xx:.1f}" y2="{MT+PH}" class="grid" opacity="0.6" />')
    parts.append(f'<text x="{xx:.1f}" y="{MT+PH+20}" class="tick" text-anchor="middle">{lbl}</text>')

# Theoretical 100 GB/s DRAM reference line
y_100 = yp(100.0)
parts.append(f'<line x1="{ML}" y1="{y_100:.1f}" x2="{ML+PW}" y2="{y_100:.1f}" class="ref-line" />')
parts.append(f'<text x="{ML + 8}" y="{y_100 - 6:.1f}" class="ref-txt" text-anchor="start">100 GB/s Apple M2 spec peak</text>')

# Axes & labels
parts.append(f'<line x1="{ML}" y1="{MT}" x2="{ML}" y2="{MT+PH}" class="axis" />')
parts.append(f'<line x1="{ML}" y1="{MT+PH}" x2="{ML+PW}" y2="{MT+PH}" class="axis" />')
parts.append(f'<text x="{ML + PW/2:.1f}" y="{H - 16}" class="axis-lbl">Working-Set Size (log₂ scale)</text>')
parts.append(f'<text x="20" y="{MT + PH/2:.1f}" class="axis-lbl" transform="rotate(-90 20 {MT + PH/2:.1f})">Read Bandwidth (GB/s, log₂ scale)</text>')

# Area & Line
pts = [(xp(k), yp(bw)) for k, bw in rows]
line_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
area_d = line_d + f" L {pts[-1][0]:.1f} {MT+PH:.1f} L {pts[0][0]:.1f} {MT+PH:.1f} Z"
parts.append(f'<path d="{area_d}" class="area" />')
parts.append(f'<path d="{line_d}" class="line" />')

for (k, bw), (x, y) in zip(rows, pts):
    lbl = f"{k/1024:g} MiB" if k >= 1024 else f"{k} KiB"
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.3" class="dot"><title>{lbl}: {bw:.1f} GB/s</title></circle>')

# Measured plateau callouts right near each flat shelf
bw_map = dict(rows)
l1_bw = max(bw_map.get(4, 0), bw_map.get(8, 0), bw_map.get(16, 0))
llc_bw = bw_map.get(512, 655.0)
slc_bw = bw_map.get(4096, 610.0)
dram_bw = bw_map.get(262144, rows[-1][1])

parts.append(f'<text x="{xp(8):.1f}" y="{yp(l1_bw) + 22:.1f}" class="zone-sub" style="fill: #b45309; font-weight: 600;">~{l1_bw:.0f} GB/s</text>')
parts.append(f'<text x="{xp(384):.1f}" y="{yp(llc_bw) + 22:.1f}" class="zone-sub" style="fill: #047857; font-weight: 600;">~{llc_bw:.0f} GB/s</text>')
parts.append(f'<text x="{xp(4096):.1f}" y="{yp(slc_bw) + 22:.1f}" class="zone-sub" style="fill: #1f4e8c; font-weight: 600;">~{slc_bw:.0f} GB/s</text>')
parts.append(f'<text x="{xp(131072):.1f}" y="{yp(dram_bw) + 20:.1f}" class="zone-sub" style="fill: #475569; font-weight: 600;">~{dram_bw:.0f}–87 GB/s</text>')

parts.append('</svg>')
OUT_SVG.write_text("\n".join(parts), encoding="utf-8")
print(f"Saved log-log 4-zone chart to {OUT_SVG}")
