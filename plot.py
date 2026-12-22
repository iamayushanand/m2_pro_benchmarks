import csv
import math
from pathlib import Path

CSV_PATH = Path("results/cache_bandwidth.csv")
OUT_SVG = Path("results/cache_bandwidth.svg")

rows = []
with CSV_PATH.open() as f:
    for r in csv.DictReader(f):
        rows.append((int(r["size_kib"]) / 1024.0, float(r["bandwidth_gbps"])))  # (MiB, GB/s)

left_rows = [(m, bw) for m, bw in rows if m <= 16.0]
right_rows = [(m, bw) for m, bw in rows if m >= 16.0]

W, H = 860, 640
ML, MR = 74, 30
PW = W - ML - MR

# Panel A (top): 0 to 16 MiB (linear)
A_TOP, A_H = 86, 225
# Panel B (bottom): 16 to 256 MiB (linear, zoomed Y: 0-180 GB/s)
B_TOP, B_H = 384, 196

A_XMAX = 16.0
A_YMAX = math.ceil((max(bw for _, bw in left_rows) * 1.12) / 200) * 200

def ax(mib: float) -> float:
    return ML + (mib / A_XMAX) * PW

def ay(bw: float) -> float:
    return A_TOP + A_H - (bw / A_YMAX) * A_H

B_XMIN, B_XMAX = 16.0, 256.0
B_YMAX = 180.0

def bx(mib: float) -> float:
    return ML + ((mib - B_XMIN) / (B_XMAX - B_XMIN)) * PW

def by(bw: float) -> float:
    return B_TOP + B_H - (bw / B_YMAX) * B_H

parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Apple M2 GPU Read Bandwidth across L1, GPU LLC, SLC, and Unified DRAM">
<style>
  :root {{
    --bg: #ffffff;
    --grid: #e5e7eb;
    --axis: #94a3b8;
    --text: #1c1b19;
    --muted: #64748b;
    --accent: #1f4e8c;
    --accent-fill: rgba(31, 78, 140, 0.09);
    --llc-band: rgba(16, 185, 129, 0.08);
    --slc-band: rgba(59, 130, 246, 0.06);
    --dram-line: #b45309;
  }}
  .bg {{ fill: var(--bg); }}
  .title {{ font: 600 16px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--text); }}
  .subtitle {{ font: 400 12px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--muted); }}
  .panel-title {{ font: 600 12.5px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--text); }}
  .axis-lbl {{ font: 500 11.5px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: var(--text); text-anchor: middle; }}
  .tick {{ font: 400 10.5px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); }}
  .grid {{ stroke: var(--grid); stroke-width: 1; }}
  .axis {{ stroke: var(--axis); stroke-width: 1.2; }}
  .line {{ fill: none; stroke: var(--accent); stroke-width: 2.3; stroke-linejoin: round; stroke-linecap: round; }}
  .area {{ fill: var(--accent-fill); }}
  .dot {{ fill: #ffffff; stroke: var(--accent); stroke-width: 1.8; }}
  .ref-line {{ stroke: var(--dram-line); stroke-width: 1.3; stroke-dasharray: 5 4; opacity: 0.85; }}
  .ref-txt {{ font: 500 10.5px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--dram-line); }}
  .band-lbl {{ font: 600 11px "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
  .band-sub {{ font: 500 10px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; fill: var(--muted); }}
</style>
<rect x="0" y="0" width="{W}" height="{H}" rx="8" class="bg" />
<text x="{ML}" y="28" class="title">Apple M2 GPU Read Bandwidth vs. Working-Set Size (Linear Scale)</text>
<text x="{ML}" y="46" class="subtitle">10-core Apple M2 · Vectorized float4 streaming reads · Median of 5 runs (hardware GPU timestamps)</text>
''']

# ==================== PANEL A: 0 - 16 MiB ====================
parts.append(f'<text x="{ML}" y="{A_TOP - 12}" class="panel-title">A. On-Chip Caches: L1, GPU LLC &amp; System Level Cache (0 – 16 MiB)</text>')

# Shaded bands: GPU LLC (0..1.75 MiB) and SLC (1.75..8 MiB)
parts.append(f'<rect x="{ax(0):.1f}" y="{A_TOP}" width="{ax(1.75) - ax(0):.1f}" height="{A_H}" fill="var(--llc-band)" />')
parts.append(f'<rect x="{ax(1.75):.1f}" y="{A_TOP}" width="{ax(8.0) - ax(1.75):.1f}" height="{A_H}" fill="var(--slc-band)" />')

for yv in range(0, int(A_YMAX) + 1, 200):
    yy = ay(yv)
    parts.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+PW}" y2="{yy:.1f}" class="grid" />')
    parts.append(f'<text x="{ML - 9}" y="{yy + 3.5:.1f}" class="tick" text-anchor="end">{yv}</text>')

for xv in range(0, 17, 2):
    xx = ax(xv)
    parts.append(f'<line x1="{xx:.1f}" y1="{A_TOP}" x2="{xx:.1f}" y2="{A_TOP+A_H}" class="grid" />')
    parts.append(f'<text x="{xx:.1f}" y="{A_TOP+A_H+17}" class="tick" text-anchor="middle">{xv} MiB</text>')

# Boundary guides at 1.75 MiB (LLC -> SLC) and 8 MiB (SLC -> DRAM)
parts.append(f'<line x1="{ax(1.75):.1f}" y1="{A_TOP}" x2="{ax(1.75):.1f}" y2="{A_TOP+A_H}" stroke="#059669" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.7" />')
parts.append(f'<line x1="{ax(8.0):.1f}" y1="{A_TOP}" x2="{ax(8.0):.1f}" y2="{A_TOP+A_H}" stroke="#1f4e8c" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.6" />')

# Axes
parts.append(f'<line x1="{ML}" y1="{A_TOP}" x2="{ML}" y2="{A_TOP+A_H}" class="axis" />')
parts.append(f'<line x1="{ML}" y1="{A_TOP+A_H}" x2="{ML+PW}" y2="{A_TOP+A_H}" class="axis" />')
parts.append(f'<text x="20" y="{A_TOP + A_H/2:.1f}" class="axis-lbl" transform="rotate(-90 20 {A_TOP + A_H/2:.1f})">Bandwidth (GB/s)</text>')

# Data curve
a_pts = [(ax(m), ay(bw)) for m, bw in left_rows]
a_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in a_pts)
a_area = a_d + f" L {a_pts[-1][0]:.1f} {A_TOP+A_H:.1f} L {a_pts[0][0]:.1f} {A_TOP+A_H:.1f} Z"
parts.append(f'<path d="{a_area}" class="area" />')
parts.append(f'<path d="{a_d}" class="line" />')
for (m, bw), (x, y) in zip(left_rows, a_pts):
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.1" class="dot"><title>{m:g} MiB: {bw:.1f} GB/s</title></circle>')

# Clean non-overlapping annotations in Panel A
bw_lookup = {round(m, 4): bw for m, bw in rows}
l1_peak = max(bw for m, bw in left_rows if m <= 0.032)
llc_mid = bw_lookup.get(1.0, 660.0)
slc_mid = bw_lookup.get(4.0, 610.0)

# L1 callout (top-left, right of the 16 KiB peak dot)
parts.append(f'<text x="{ax(0.28):.1f}" y="{ay(l1_peak) + 4:.1f}" class="band-lbl" style="fill: #047857;">L1 (~16 KiB): {l1_peak:.0f} GB/s</text>')

# GPU LLC callout (just right of the 1.75 MiB line, near top)
parts.append(f'<text x="{ax(1.75) + 8:.1f}" y="{A_TOP + 22}" class="band-lbl" style="fill: #047857;">← GPU LLC (~1.75 MiB): ~{llc_mid:.0f} GB/s</text>')

# SLC callout (centered cleanly above the 2-6 MiB plateau)
parts.append(f'<text x="{ax(4.8):.1f}" y="{ay(slc_mid) - 34:.1f}" class="band-lbl" style="fill: var(--accent); text-anchor: middle;">SLC (~8 MiB)</text>')
parts.append(f'<text x="{ax(4.8):.1f}" y="{ay(slc_mid) - 19:.1f}" class="band-sub" style="text-anchor: middle;">~{slc_mid:.0f} GB/s</text>')

# 8 MiB SLC cliff callout
parts.append(f'<text x="{ax(8.0) + 10:.1f}" y="{A_TOP + 22}" class="band-lbl" style="fill: var(--accent);">8 MiB SLC cliff</text>')
parts.append(f'<text x="{ax(8.0) + 10:.1f}" y="{A_TOP + 37}" class="band-sub">exceeds SLC → spills to DRAM</text>')

# ==================== PANEL B: 16 - 256 MiB (Zoomed Y: 0-180 GB/s) ====================
parts.append(f'<text x="{ML}" y="{B_TOP - 12}" class="panel-title">B. Unified Memory DRAM Regime (16 – 256 MiB, zoomed Y-axis)</text>')

for yv in range(0, 181, 30):
    yy = by(yv)
    parts.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+PW}" y2="{yy:.1f}" class="grid" />')
    parts.append(f'<text x="{ML - 9}" y="{yy + 3.5:.1f}" class="tick" text-anchor="end">{yv}</text>')

for xv in [16, 48, 80, 112, 144, 176, 208, 240, 256]:
    xx = bx(xv)
    parts.append(f'<line x1="{xx:.1f}" y1="{B_TOP}" x2="{xx:.1f}" y2="{B_TOP+B_H}" class="grid" />')
    parts.append(f'<text x="{xx:.1f}" y="{B_TOP+B_H+17}" class="tick" text-anchor="middle">{xv} MiB</text>')

# 100 GB/s Apple spec line
y_100 = by(100.0)
parts.append(f'<line x1="{ML}" y1="{y_100:.1f}" x2="{ML+PW}" y2="{y_100:.1f}" class="ref-line" />')
parts.append(f'<text x="{ML + PW - 6}" y="{y_100 - 7:.1f}" class="ref-txt" text-anchor="end">100 GB/s Apple M2 spec peak</text>')

# Axes
parts.append(f'<line x1="{ML}" y1="{B_TOP}" x2="{ML}" y2="{B_TOP+B_H}" class="axis" />')
parts.append(f'<line x1="{ML}" y1="{B_TOP+B_H}" x2="{ML+PW}" y2="{B_TOP+B_H}" class="axis" />')
parts.append(f'<text x="{ML + PW/2:.1f}" y="{H - 16}" class="axis-lbl">Working-Set Size (MiB, linear)</text>')
parts.append(f'<text x="20" y="{B_TOP + B_H/2:.1f}" class="axis-lbl" transform="rotate(-90 20 {B_TOP + B_H/2:.1f})">Bandwidth (GB/s)</text>')

# Data curve
b_pts = [(bx(m), by(bw)) for m, bw in right_rows]
b_d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in b_pts)
b_area = b_d + f" L {b_pts[-1][0]:.1f} {B_TOP+B_H:.1f} L {b_pts[0][0]:.1f} {B_TOP+B_H:.1f} Z"
parts.append(f'<path d="{b_area}" class="area" />')
parts.append(f'<path d="{b_d}" class="line" />')
for (m, bw), (x, y) in zip(right_rows, b_pts):
    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.3" class="dot"><title>{m:g} MiB: {bw:.1f} GB/s</title></circle>')

dram_64 = bw_lookup.get(64.0, 87.0)
dram_256 = right_rows[-1][1]
parts.append(f'<text x="{bx(175):.1f}" y="{by(dram_256) + 28:.1f}" class="band-lbl" style="fill: var(--accent); text-anchor: middle;">Sustained Unified DRAM</text>')
parts.append(f'<text x="{bx(175):.1f}" y="{by(dram_256) + 43:.1f}" class="band-sub" style="text-anchor: middle;">{dram_256:.1f} – {dram_64:.1f} GB/s (64 – 256 MiB)</text>')

parts.append('</svg>')
OUT_SVG.write_text("\n".join(parts), encoding="utf-8")
print(f"Saved stacked 2-panel linear chart to {OUT_SVG}")
