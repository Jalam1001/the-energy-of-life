#!/usr/bin/env python3
"""Generate figures/07-electromagnetic-spectrum-figure.html (published Figure 7.1).

The approved Chapter 7 master keeps its original figure and caption byte-for-byte.
The published page and PDF replace that <figure> with this phone- and print-friendly
version (see "figure_override" in book.json). Citation superscripts [9]-[12] and their
links are copied from the master caption unchanged.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = "../references/07-electromagnetic-spectrum-suggested-readings.html"
X0, X1 = 20.0, 340.0            # axis from 250 nm to 6 um (log scale)
L0, L1 = math.log10(250), math.log10(6000)


def X(nm: float) -> float:
    return X0 + (math.log10(nm) - L0) / (L1 - L0) * (X1 - X0)


def f(v: float) -> str:
    return f"{v:.1f}"


AX = 224  # axis y
parts = []
a = parts.append
a(f'<svg viewBox="0 0 372 352" role="img" aria-labelledby="spectrum-title spectrum-desc" xmlns="http://www.w3.org/2000/svg" class="spectrum-fig">')
a('<title id="spectrum-title">Wavelengths discussed in Chapter 7</title>')
a('<desc id="spectrum-desc">A horizontal logarithmic wavelength axis, increasing from left to right, '
  'from 250 nanometers to 6 micrometers and continuing toward far infrared. Shaded bands mark UVB, '
  'about 280 to 315 nanometers, and visible light. Four individual markers show the study wavelengths: '
  '670 nanometers, 850 nanometers, 3.45 micrometers or 87 terahertz, and 4.22 micrometers or 71 terahertz. '
  'A dashed open marker at 103 terahertz, about 2.9 micrometers, shows a model-predicted feature that was '
  'not resolved separately. It is not one of the two ATP experiment wavelengths.</desc>')
a('<defs><linearGradient id="visible-colors"><stop stop-color="#664096"/><stop offset=".24" stop-color="#3b64af"/>'
  '<stop offset=".48" stop-color="#47885c"/><stop offset=".7" stop-color="#ddbd45"/><stop offset="1" stop-color="#aa4734"/></linearGradient>'
  '<linearGradient id="far-ir" x1="0" x2="1"><stop stop-color="#8a2a1c" stop-opacity="0"/><stop offset="1" stop-color="#8a2a1c" stop-opacity=".55"/></linearGradient></defs>')
a('<g font-family="system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif" fill="#1d1a16" font-size="16">')
a('<text x="20" y="20" font-size="16" font-weight="700">Wavelength increases →</text>')

# axis + bands
a(f'<path d="M{X0} {AX}H{X1}" stroke="#3d352b" stroke-width="2.5"/>')
a(f'<rect x="{f(X1 - 40)}" y="{AX - 5}" width="40" height="10" fill="url(#far-ir)"/>')
a(f'<path d="M{X1} {AX}H358m-9-6 9 6-9 6" fill="none" stroke="#3d352b" stroke-width="2.5"/>')
uv0, uv1, v0, v1 = X(280), X(315), X(380), X(750)
a(f'<rect x="{f(uv0)}" y="{AX - 9}" width="{f(uv1 - uv0)}" height="18" fill="#7c59a3"/>')
a(f'<rect x="{f(v0)}" y="{AX - 9}" width="{f(v1 - v0)}" height="18" fill="url(#visible-colors)"/>')

# axis ticks (log)
for nm, label in [(300, "300 nm"), (500, ""), (1000, "1 μm"), (2000, "2 μm"), (5000, "5 μm")]:
    x = X(nm)
    a(f'<path d="M{f(x)} {AX + 9}v7" stroke="#3d352b" stroke-width="1.5"/>'
      + (f'<text x="{f(x)}" y="{AX + 33}" text-anchor="middle" font-size="13.5" fill="#3d352b">{label}</text>' if label else ""))

# band labels (below the tick labels)
yb = AX + 70
a(f'<path d="M{f(uv0)} {AX + 40}v8M{f(uv0)} {AX + 48}H{f(uv1)}M{f(uv1)} {AX + 48}v-8" fill="none" stroke="#7c59a3" stroke-width="1.6"/>')
a(f'<text x="{f((uv0 + uv1) / 2)}" y="{yb}" text-anchor="middle" font-weight="700">UVB</text>')
a(f'<text x="20" y="{yb + 19}" font-size="14.5">≈280–315 nm</text>')
a(f'<path d="M{f(v0)} {AX + 40}v8M{f(v0)} {AX + 48}H{f(v1)}M{f(v1)} {AX + 48}v-8" fill="none" stroke="#3d352b" stroke-width="1.6"/>')
a(f'<text x="{f((v0 + v1) / 2 + 12)}" y="{yb}" text-anchor="middle" font-weight="700">Visible</text>')
a(f'<text x="358" y="{yb}" text-anchor="end" font-weight="700">Toward far infrared →</text>')
a(f'<text x="186" y="{yb + 44}" text-anchor="middle" font-size="14" fill="#3d352b">Logarithmic wavelength axis</text>')


def marker(shape, x, y, fill, stroke="#fff"):
    if shape == "circle":
        return f'<circle cx="{f(x)}" cy="{y}" r="6.5" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
    if shape == "square":
        return f'<rect x="{f(x - 6)}" y="{y - 6}" width="12" height="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
    if shape == "diamond":
        return f'<path d="M{f(x)} {y - 8}l8 8-8 8-8-8z" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
    if shape == "triangle":
        return f'<path d="M{f(x)} {y - 8}l8 14h-16z" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'


def leader(x, ytop, color, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="M{f(x)} {AX - 8}V{ytop}" stroke="{color}" stroke-width="1.8"{d}/>'


# marker colours (distinct shapes and hues)
C670, C850, C345, C422, C103 = "#b3261e", "#8a4a00", "#1d5f9a", "#0b6b5d", "#4a4a4a"
x670, x850, x103, x345, x422 = X(670), X(850), X(2910), X(3450), X(4220)

# 103 THz: model-predicted, dashed open marker, three-line label ending at its leader
y = 108
a(leader(x103, y + 8, C103, "4 3"))
a(f'<text x="{f(x103 + 4)}" y="{y - 38}" text-anchor="end" font-weight="700" fill="{C103}">103 THz (≈2.9 μm)</text>')
a(f'<text x="{f(x103 + 4)}" y="{y - 19}" text-anchor="end" font-size="14.5" fill="{C103}">model prediction,</text>')
a(f'<text x="{f(x103 + 4)}" y="{y + 2}" text-anchor="end" font-size="14.5" fill="{C103}">not resolved separately</text>')
a(f'<circle cx="{f(x103)}" cy="{AX}" r="6.5" fill="#fff" stroke="{C103}" stroke-width="2.2" stroke-dasharray="3 2"/>')

# 850 nm
y = 144
a(leader(x850, y + 3, C850))
a(f'<text x="{f(x850 + 6)}" y="{y + 4}" font-weight="700" fill="{C850}">850 nm</text>')
a(f'<text x="{f(x850 + 6)}" y="{y + 21}" font-size="14.5" fill="{C850}">near infrared</text>')
a(marker("square", x850, AX, C850))

# 3.45 um / 87 THz
y = 144
a(leader(x345, y + 3, C345))
a(f'<text x="{f(x345 + 6)}" y="{y + 4}" font-weight="700" fill="{C345}">3.45 μm</text>')
a(f'<text x="{f(x345 + 6)}" y="{y + 21}" font-size="14.5" fill="{C345}">87 THz</text>')
a(marker("diamond", x345, AX, C345))

# 4.22 um / 71 THz
y = 188
a(leader(x422, y + 3, C422))
a(f'<text x="{f(x422 + 6)}" y="{y + 4}" font-weight="700" fill="{C422}">4.22 μm</text>')
a(f'<text x="{f(x422 + 6)}" y="{y + 21}" font-size="14.5" fill="{C422}">71 THz</text>')
a(marker("triangle", x422, AX, C422))

# 670 nm (label to the left of its leader)
y = 172
a(leader(x670, y + 3, C670))
a(f'<text x="{f(x670 - 6)}" y="{y + 4}" text-anchor="end" font-weight="700" fill="{C670}">670 nm</text>')
a(f'<text x="{f(x670 - 6)}" y="{y + 21}" text-anchor="end" font-size="14.5" fill="{C670}">red</text>')
a(marker("circle", x670, AX, C670))
a('</g></svg>')

caption = (
    '<figcaption><em>Figure 7.1 — Wavelengths discussed in this chapter. The horizontal axis shows wavelength on a '
    'logarithmic scale, increasing from left to right and continuing toward far infrared. Shaded bands mark UVB, '
    'at roughly 280–315 nm, and visible light. Each study wavelength is a single marker: 670 nm in red, '
    '850 nm in near infrared, and the two mid-infrared exposures at 3.45 μm (87 THz) and 4.22 μm (71 THz). '
    'The dashed open marker at 103 THz (about 2.9 μm) is a feature predicted by a model that was not resolved '
    'separately; it is not one of the two ATP experiment wavelengths.</em>'
    f'<sup><a href="{REF}#who" aria-label="Reference 9">[9]</a> <a href="{REF}#powner" aria-label="Reference 10">[10]</a> '
    f'<a href="{REF}#meihami" aria-label="Reference 11">[11]</a> <a href="{REF}#yang" aria-label="Reference 12">[12]</a></sup></figcaption>'
)
out = ROOT / "figures" / "07-electromagnetic-spectrum-figure.html"
out.parent.mkdir(exist_ok=True)
out.write_text("<figure>" + "\n".join(parts) + caption + "</figure>\n", encoding="utf-8")
print("wrote", out.relative_to(ROOT), f"(markers at x = {[round(v,1) for v in (x670,x850,x103,x345,x422)]})")
