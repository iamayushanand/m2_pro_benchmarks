import csv
import math
from pathlib import Path

CSV_PATH = Path("results/cache_latency.csv")
OUT_SVG = Path("results/cache_latency.svg")

rows = []
with CSV_PATH.open() as f:
    for r in csv.DictReader(f):
        rows.append((int(r["size_kib"]), float(r["latency_ns"])))

W, H = 900, 490
ML, MR, MT, MB = 76, 32, 66, 66
PW = W - ML - MR
PH = H - MT - MB

X_MIN_LOG = math.log2(rows[0][0])
X_MAX_LOG = math.log2(rows[-1][0])

max_ns = max(ns for _, ns in rows)
y_step = 50 if max_ns > 200 else 25
Y_MAX = math.ceil((max_ns * 1.15) / y_step) * y_step

def xp(kib: float) -> float:
    return ML + ((math.log2(kib) - X_MIN_LOG) / (X_MAX_LOG - X_MIN_LOG)) * PW

def yp(ns: float) -> float:
    return MT + PH - (ns / Y_MAX) * PH

x_ticks = [
    (2, "2K"), (8, "8K"), (16, "16K"), (64, "64K"), (256, "256K"),
    (1024, "1M"), (2048, "2M"), (8192, "8M"), (32768, "32M"), (131072, "128M")
]

parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Apple M2 GPU Memory Latency vs Working-Set Size (Pointer Chasing)">
<style>
  :root {{
    --bg: #ffffff;
    --grid: #e5e7eb;
    --axis: #94a3b8;
    --text: #1c1b19;
    --muted: #64748b;
    --accent: #1f4e8c;
    --accent-fill: rgba(31, 78, 140, 0.09);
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
  .zone-title {{ font: 600 11.5px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; text-anchor: middle; }}
  .zone-sub {{ font: 500 10px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); text-anchor: middle; }}
</style>
<rect x="0" y="0" width="{W}" height="{H}" rx="8" class="bg" />
<text x="{ML}" y="28" class="title">Apple M2 GPU Memory Hierarchy: Load Latency vs. Working-Set Size</text>
<text x="{ML}" y="46" class="subtitle">1-thread random pointer chasing (128 B cache-line stride) · Median of 5 runs (GPU hardware timestamps)</text>
''']

zones = [
    (2, 16, "rgba(245, 158, 11, 0.08)", "#b45309", "L1 Cache", "≤ 16 KiB"),
    (16, 1792, "rgba(16, 185, 129, 0.07)", "#047857", "GPU LLC (L2)", "~1.75 MiB"),
    (1792, 8192, "rgba(59, 130, 246, 0.07)", "#1f4e8c", "SLC", "8 MiB"),
    (8192, 131072, "rgba(100, 116, 139, 0.05)", "#475569", "Unified DRAM", "> 8 MiB"),
]
for k0, k1, fill, color, ztitle, zsub in zones:
    x0, x1 = xp(k0), xp(k1)
    parts.append(f'<rect x="{x0:.1f}" y="{MT}" width="{x1 - x0:.1f}" height="{PH}" fill="{fill}" />')
    cx = (x0 + x1) / 2.0
    parts.append(f'<text x="{cx:.1f}" y="{MT + 20}" class="zone-title" style="fill: {color};">{ztitle}</text>')
    parts.append(f'<text x="{cx:.1f}" y="{MT + 35}" class="zone-sub">{zsub}</text>')

for kb, col in [(16, "#b45309"), (1792, "#059669"), (8192, "#1f4e8c")]:
    xx = xp(kb)
    parts.append(f'<line x1="{xx:.1f}" y1="{MT}" x2="{xx:.1f}" y2="{MT+PH}" stroke="{col}" stroke-width="1.15" stroke-dasharray="4 3" opacity="0.55" />')

yv = 0
while yv <= Y_MAX:
    yy = yp(yv)
    parts.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+PW}" y2="{yy:.1f}" class="grid" />')
    parts.append(f'<text x="{ML - 10}" y="{yy + 4:.1f}" class="tick" text-anchor="end">{int(yv)} ns</text>')
    yv += y_step

for kib, lbl in x_ticks:
    xx = xp(kib)
    parts.append(f'<line x1="{xx:.1f}" y1="{MT}" x2="{xx:.1f}" y2="{MT+PH}" class="grid" opacity="0.6" />')
    parts.append(f'<text x="{xx:.1f}" y="{MT+PH+20}" class="tick" text-anchor="middle">{lbl}</text>')

parts.append(f'<line x1="{ML}" y1="{MT}" x2="{ML}" y2="{MT+PH}" class="axis" />')
parts.append(f'<line x1="{ML}" y1="{MT+PH}" x2="{ML+PW}" y2="{MT+PH}" class="axis" />')
parts.append(f'<text x="{ML + PW/2:.1f}" y="{H - 16}" class="axis-lbl">Working-Set Size (log₂ scale)</text>')
parts.append(f'<text x="18" y="{MT + PH/2:.1f}" class="axis-lbl" transform="rotate(-90 18 {MT + PH/2:.1f})">Load Latency (ns)</text>')

pts = [(xp(k), yp(ns)) for k, ns in rows]
line_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
area_d = line_d + f" L {pts[-1][0]:.1f} {MT+PH:.1f} L {pts[0][0]:.1f} {MT+PH:.1f} Z"
parts.append(f'<path d="{area_d}" class="area" />')
parts.append(f'<path d="{line_d}" class="line" />')

for (k, ns), (x, y) in zip(rows, pts):
    lbl = f"{k/1024:g} MiB" if k >= 1024 else f"{k} KiB"
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.3" class="dot"><title>{lbl}: {ns:.1f} ns</title></circle>')

# Measured plateau callouts
ns_map = dict(rows)
l1_ns = ns_map.get(4, rows[0][1])
llc_ns = ns_map.get(512, 60.0)
slc_ns = ns_map.get(4096, 100.0)
dram_ns = ns_map.get(131072, rows[-1][1])

parts.append(f'<text x="{xp(6):.1f}" y="{yp(l1_ns) - 14:.1f}" class="zone-sub" style="fill: #b45309; font-weight: 600;">{l1_ns:.0f} ns</text>')
parts.append(f'<text x="{xp(384):.1f}" y="{yp(llc_ns) - 16:.1f}" class="zone-sub" style="fill: #047857; font-weight: 600;">~{llc_ns:.0f} ns</text>')
parts.append(f'<text x="{xp(3072) - 6:.1f}" y="{yp(slc_ns) - 22:.1f}" class="zone-sub" style="fill: #1f4e8c; font-weight: 600;">~{slc_ns:.0f} ns</text>')
parts.append(f'<text x="{xp(48000):.1f}" y="{yp(dram_ns) - 16:.1f}" class="zone-sub" style="fill: #475569; font-weight: 600;">~200–{dram_ns:.0f} ns</text>')

parts.append('</svg>')
OUT_SVG.write_text("\n".join(parts), encoding="utf-8")
print(f"Saved latency chart to {OUT_SVG}")
