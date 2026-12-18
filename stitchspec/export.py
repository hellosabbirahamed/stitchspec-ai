"""Exporters: SVG preview, A4-tiled PDF (reportlab) and DXF (ezdxf)."""
from __future__ import annotations

import io
import math

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment
from reportlab.pdfgen import canvas
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from .engine import Piece

CM = 72 / 2.54
PW, PH = 21.0, 29.7                  # A4 in cm
M, OV = 1.0, 1.0                     # page margin, tile overlap
UW, UH = PW - 2 * M, PH - 2 * M      # printable area
SX, SY = UW - OV, UH - OV            # tile step


def arrow_heads(a, b, both=False, h=0.8):
    ux, uy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(ux, uy) or 1
    ux, uy = ux / d, uy / d
    vx, vy = -uy, ux

    def head(tip, s):
        return [tip, (tip[0] - s * ux * h + vx * h * .35, tip[1] - s * uy * h + vy * h * .35),
                (tip[0] - s * ux * h - vx * h * .35, tip[1] - s * uy * h - vy * h * .35)]
    return [head(b, 1)] + ([head(a, -1)] if both else [])


# --------------------------------------------------------------------- SVG
def _pts(p):
    return " ".join(f"{x:.3f},{y:.3f}" for x, y in p)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_svg(pieces: list[Piece], W: float, H: float, header: str) -> str:
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.2f}cm" height="{H:.2f}cm" '
         f'viewBox="0 0 {W:.2f} {H:.2f}" font-family="Helvetica, Arial, sans-serif">',
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         f'<text x="2" y="1.4" font-size="0.85" fill="#333">{_esc(header)}</text>']
    for pc in pieces:
        o.append(f'<polygon points="{_pts(pc.cut)}" fill="#faf7f0" stroke="#111" stroke-width="0.08" stroke-linejoin="miter"/>')
        o.append(f'<polygon points="{_pts(pc.stitch)}" fill="none" stroke="#c0392b" stroke-width="0.05" stroke-dasharray="0.35 0.25"/>')
        if pc.fold:
            o.append(f'<polyline points="{_pts(pc.fold)}" fill="none" stroke="#1f6fd1" stroke-width="0.09" stroke-dasharray="1.2 0.3 0.2 0.3"/>')
        for n in pc.notches:
            o.append(f'<polyline points="{_pts(n)}" fill="none" stroke="#111" stroke-width="0.09"/>')
        if pc.grain:
            a, b = pc.grain
            o.append(f'<polyline points="{_pts(pc.grain)}" fill="none" stroke="#555" stroke-width="0.06"/>')
            for h in arrow_heads(a, b, both=True):
                o.append(f'<polygon points="{_pts(h)}" fill="#555"/>')
        for x, y, s, t, anchor in pc.texts:
            o.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{s}" text-anchor="{anchor}" fill="#222">{_esc(t)}</text>')
    o.append("</svg>")
    return "\n".join(o)


# --------------------------------------------------------------------- PDF
def _poly(c, P, pts, close=True):
    p = c.beginPath()
    p.moveTo(*P(*pts[0]))
    for q in pts[1:]:
        p.lineTo(*P(*q))
    if close:
        p.close()
    c.drawPath(p, stroke=1, fill=0)


def _text(c, P, x, y, size, s, anchor):
    c.setFont("Helvetica", size * CM)
    px, py = P(x, y)
    (c.drawCentredString if anchor == "middle" else c.drawString)(px, py, s)


def _draw_pieces(c, P, pieces):
    for pc in pieces:
        c.setStrokeColorRGB(0, 0, 0); c.setLineWidth(1.1); c.setDash()
        _poly(c, P, pc.cut)
        c.setStrokeColorRGB(.75, .15, .1); c.setLineWidth(.6); c.setDash(4, 3)
        _poly(c, P, pc.stitch)
        if pc.fold:
            c.setStrokeColorRGB(.12, .43, .82); c.setLineWidth(.8); c.setDash([7, 2, 1, 2])
            _poly(c, P, pc.fold, close=False)
        c.setDash(); c.setStrokeColorRGB(0, 0, 0); c.setLineWidth(.9)
        for n in pc.notches:
            _poly(c, P, n, close=False)
        if pc.grain:
            c.setStrokeColorRGB(.33, .33, .33); c.setLineWidth(.6)
            _poly(c, P, pc.grain, close=False)
            c.setFillColorRGB(.33, .33, .33)
            for h in arrow_heads(*pc.grain, both=True):
                p = c.beginPath(); p.moveTo(*P(*h[0])); p.lineTo(*P(*h[1])); p.lineTo(*P(*h[2])); p.close()
                c.drawPath(p, stroke=0, fill=1)
        c.setFillColorRGB(.1, .1, .1)
        for x, y, s, t, a in pc.texts:
            _text(c, P, x, y, s, t, a)


def _cover(c, pieces, tiles, rows, cols, W, H, meta, total):
    def T(x, y, size, s, font="Helvetica"):
        c.setFont(font, size)
        c.drawString(x * CM, (PH - y) * CM, s)
    c.setFillColorRGB(.1, .1, .1)
    T(M, 2.0, 20, "StitchSpec AI pattern pack", "Helvetica-Bold")
    T(M, 3.0, 10, meta["title"])
    T(M, 3.7, 9, f"{total} pages (this cover + {total - 1} pattern pages)  |  A4  |  print at 100% / actual size")
    T(M, 4.4, 9, meta["allowances"])
    # calibration square
    x0, y0 = M + 0.5, 6.5
    c.setStrokeColorRGB(0, 0, 0); c.setLineWidth(1)
    c.rect(x0 * CM, (PH - y0 - 10) * CM, 10 * CM, 10 * CM)
    T(x0 + 0.4, y0 + 5.2, 10, "CALIBRATION SQUARE", "Helvetica-Bold")
    T(x0 + 0.4, y0 + 5.9, 9, "Must measure exactly 10 x 10 cm.")
    T(x0 + 0.4, y0 + 6.5, 9, "If not, reprint with scaling set to 100%")
    T(x0 + 0.4, y0 + 7.1, 9, "(not 'fit to page').")
    # tile map
    mx, my = 12.8, 6.5
    s = min(6.7 / (cols * SX), 10 / (rows * SY))
    P = lambda x, y: ((mx + x * s) * CM, (PH - my - y * s) * CM)
    T(mx, my - 0.5, 9, "Assembly map (page numbers)", "Helvetica-Bold")
    c.setLineWidth(.4); c.setStrokeColorRGB(.6, .6, .6)
    for i, (r, k) in enumerate(tiles, start=2):
        bx, by = P(k * SX, (r + 1) * SY)
        c.rect(bx, by, SX * s * CM, SY * s * CM)
        c.setFont("Helvetica", 6); c.setFillColorRGB(.3, .3, .3)
        c.drawCentredString(bx + SX * s * CM / 2, by + SY * s * CM / 2 - 2, str(i))
    c.setStrokeColorRGB(.1, .1, .1); c.setLineWidth(.6); c.setDash()
    for pc in pieces:
        _poly(c, P, pc.cut)
    c.setFillColorRGB(.1, .1, .1)
    steps = ["1. Print the pattern pages at 100% and check the square above.",
             "2. Trim the top and left margin of every page along the dashed frame.",
             "3. Lay pages out as in the map; overlay each page on its left/upper neighbour",
             "    so the printed lines match, then tape.",
             "4. Cut on the solid line (includes seam allowance). Red dashed = stitch line.",
             "5. Notches: neckband quarter marks match CF, CB and shoulder seams.",
             "6. Pieces: " + "; ".join(f"{p.name} - {p.qty}" for p in pieces)]
    for i, line in enumerate(steps):
        T(M, 19.2 + i * 0.7, 9, line)


def to_pdf(pieces: list[Piece], W: float, H: float, meta: dict) -> tuple[bytes, int]:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PW * CM, PH * CM))
    c.setTitle(meta["title"]); c.setAuthor("StitchSpec AI")
    cols, rows = max(1, math.ceil((W - OV) / SX)), max(1, math.ceil((H - OV) / SY))
    shape = unary_union([Polygon(p.cut).buffer(0.2) for p in pieces])
    tiles = [(r, k) for r in range(rows) for k in range(cols)
             if shape.intersects(box(k * SX, r * SY, k * SX + UW, r * SY + UH))]
    total = len(tiles) + 1
    _cover(c, pieces, tiles, rows, cols, W, H, meta, total)
    c.showPage()
    for i, (r, k) in enumerate(tiles, start=2):
        tx, ty = k * SX, r * SY
        P = lambda x, y, tx=tx, ty=ty: ((M + x - tx) * CM, (PH - M - (y - ty)) * CM)
        c.saveState()
        clip = c.beginPath(); clip.rect(M * CM, M * CM, UW * CM, UH * CM)
        c.clipPath(clip, stroke=0, fill=0)
        _draw_pieces(c, P, pieces)
        c.restoreState()
        c.setStrokeColorRGB(.6, .6, .6); c.setLineWidth(.4); c.setDash(2, 2)
        c.rect(M * CM, M * CM, UW * CM, UH * CM); c.setDash()
        for x, y in ((M, M), (M + UW, M), (M, M + UH), (M + UW, M + UH)):
            c.line((x - .5) * CM, y * CM, (x + .5) * CM, y * CM)
            c.line(x * CM, (y - .5) * CM, x * CM, (y + .5) * CM)
        c.setFont("Helvetica", 7); c.setFillColorRGB(.3, .3, .3)
        c.drawString(M * CM, .45 * CM, f"Page {i}/{total}  |  Row {r + 1}, Col {k + 1}  |  trim top + left margin, overlay on neighbours")
        c.showPage()
    c.save()
    return buf.getvalue(), total


# --------------------------------------------------------------------- DXF
def to_dxf(pieces: list[Piece], H: float) -> bytes:
    doc = ezdxf.new("R2010", setup=True)
    doc.units = units.CM
    for name, color in (("CUT", 7), ("STITCH", 1), ("FOLD", 5), ("NOTCH", 3), ("GRAIN", 8), ("TEXT", 2)):
        doc.layers.add(name, color=color)
    msp = doc.modelspace()
    F = lambda pts: [(x, H - y) for x, y in pts]
    for pc in pieces:
        msp.add_lwpolyline(F(pc.cut), close=True, dxfattribs={"layer": "CUT"})
        msp.add_lwpolyline(F(pc.stitch), close=True, dxfattribs={"layer": "STITCH", "linetype": "DASHED"})
        if pc.fold:
            msp.add_lwpolyline(F(pc.fold), dxfattribs={"layer": "FOLD", "linetype": "DASHDOT"})
        for n in pc.notches:
            msp.add_lwpolyline(F(n), dxfattribs={"layer": "NOTCH"})
        if pc.grain:
            msp.add_lwpolyline(F(pc.grain), dxfattribs={"layer": "GRAIN"})
            for h in arrow_heads(*pc.grain, both=True):
                msp.add_lwpolyline(F(h), close=True, dxfattribs={"layer": "GRAIN"})
        for x, y, s, t, a in pc.texts:
            msp.add_text(t, height=s, dxfattribs={"layer": "TEXT"}).set_placement(
                (x, H - y), align=TextEntityAlignment.CENTER if a == "middle" else TextEntityAlignment.LEFT)
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
