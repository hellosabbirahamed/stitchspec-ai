"""Parametric crewneck T-shirt drafting.

Units are centimetres. The y axis points DOWN (screen convention).
Front/back bodices are half pieces drawn against the fold (x = 0 is centre).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from shapely.geometry import Point, Polygon, box

Pt = tuple[float, float]

LIMITS = {
    "chest_circumference": (60, 160),
    "body_length_hps": (45, 95),
    "shoulder_width": (32, 62),
    "sleeve_length": (12, 70),
    "bicep_circumference": (20, 65),
    "neck_width": (13, 26),
    "neck_drop_front": (5, 18),
    "neck_drop_back": (1.5, 5),
    "seam_allowance_cm": (0.5, 2.5),
    "hem_allowance_cm": (1.5, 4.5),
    "neckband_width_cm": (1.0, 4.0),
}
DEFAULTS = {"seam_allowance_cm": 1.0, "hem_allowance_cm": 2.5, "neckband_width_cm": 2.0}
FITS = ("slim", "regular", "oversized")


@dataclass
class Piece:
    name: str
    qty: str
    cut: list[Pt]
    stitch: list[Pt]
    fold: list[Pt] | None = None
    grain: list[Pt] | None = None
    notches: list[list[Pt]] = field(default_factory=list)
    texts: list[tuple] = field(default_factory=list)  # (x, y, size_cm, text, anchor)

    def moved(self, dx: float, dy: float) -> "Piece":
        mv = lambda pts: [(x + dx, y + dy) for x, y in pts]
        return Piece(
            self.name, self.qty, mv(self.cut), mv(self.stitch),
            mv(self.fold) if self.fold else None,
            mv(self.grain) if self.grain else None,
            [mv(n) for n in self.notches],
            [(x + dx, y + dy, s, t, a) for x, y, s, t, a in self.texts],
        )


# ----------------------------------------------------------------- geometry
def bez(p0: Pt, p1: Pt, p2: Pt, p3: Pt, n: int = 40) -> list[Pt]:
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((
            u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
        ))
    return out


def plen(pts: list[Pt]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def offset_cut(pts: list[Pt], d: float, clip_x: float | None = None) -> list[Pt]:
    """Cut line = stitch line offset outward by d (mitred); optionally clipped at a fold."""
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    out = poly.buffer(d, join_style=2, mitre_limit=3.0)
    if clip_x is not None:
        out = out.intersection(box(clip_x, -1000, 10000, 10000))
    if out.geom_type != "Polygon":
        out = max(out.geoms, key=lambda g: g.area)
    return [(round(x, 3), round(y, 3)) for x, y in out.simplify(0.003).exterior.coords][:-1]


def notch(curve: list[Pt], frac: float, stitch: list[Pt], length: float) -> list[Pt] | None:
    """Short tick pointing out of the stitch line at `frac` of the curve length."""
    target, acc = frac * plen(curve), 0.0
    poly = Polygon(stitch)
    for a, b in zip(curve, curve[1:]):
        d = math.dist(a, b)
        if d and acc + d >= target:
            f = (target - acc) / d
            p = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            ux, uy = -(b[1] - a[1]) / d, (b[0] - a[0]) / d
            if poly.contains(Point(p[0] + ux * 0.05, p[1] + uy * 0.05)):
                ux, uy = -ux, -uy
            return [p, (p[0] + ux * length, p[1] + uy * length)]
        acc += d
    return None


# --------------------------------------------------------------- validation
def validate(p: dict) -> tuple[dict, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    c: dict = {}
    for k, (lo, hi) in LIMITS.items():
        raw = p.get(k, DEFAULTS.get(k))
        if raw is None:
            errors.append(f"{k} is missing")
            continue
        try:
            v = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{k} must be a number in cm")
            continue
        if not lo <= v <= hi:
            errors.append(f"{k} = {v:g} cm is outside the realistic range {lo:g}-{hi:g} cm. Ask the user to double-check it.")
        c[k] = v

    fit = p.get("fit", "regular")
    if fit not in FITS:
        errors.append(f"fit must be one of {FITS}")
    try:
        stretch = float(p.get("fabric_stretch_percent"))
        if not 0 <= stretch <= 100:
            raise ValueError
    except (TypeError, ValueError):
        errors.append("fabric_stretch_percent must be 0-100 (about 0-5 rigid cotton, 25-40 jersey)")
        stretch = 0.0
    if errors:
        return c, errors, warnings

    if fit == "slim" and stretch < 15:
        errors.append("slim fit needs fabric stretch of at least 15%; choose regular fit or a stretchier fabric")
    if (c["shoulder_width"] - c["neck_width"]) / 2 < 3:
        errors.append("shoulder seam would be under 3 cm: reduce neck_width or increase shoulder_width")
    c.update(fit=fit, stretch=stretch, size_label=str(p.get("size_label") or "custom"),
             fabric_type=p.get("fabric_type") or ("stretch_knit" if stretch >= 15 else "low_stretch"))
    return c, errors, warnings


# -------------------------------------------------------------------- build
def build(c: dict) -> tuple[list[Piece], dict, list[str], list[str]]:
    C, L, S = c["chest_circumference"], c["body_length_hps"], c["shoulder_width"]
    SL, B = c["sleeve_length"], c["bicep_circumference"]
    N, Df, Db = c["neck_width"], c["neck_drop_front"], c["neck_drop_back"]
    sa, ha, fw = c["seam_allowance_cm"], c["hem_allowance_cm"], c["neckband_width_cm"]
    fit, stretch, label = c["fit"], c["stretch"], c["size_label"]
    warns: list[str] = []

    nx, sx, hw = N / 2, S / 2, C / 4
    drop = 0.105 * S                      # shoulder slope
    A = 0.2 * C + 3                       # armhole depth from HPS
    if A > L - 18:
        A = L - 18
        warns.append("Body length is short for this chest, so the armhole depth was reduced.")
    if hw < sx + 0.5:
        warns.append("Half chest is almost as wide as half shoulder, so the armhole will look very straight. Check chest and shoulder values.")
    hx = hw + {"slim": -1.0, "regular": 0.0, "oversized": 0.0}[fit]   # hem half-width
    dy = A - drop
    tick = min(0.6, sa * 0.7)

    def neck(nd: float) -> list[Pt]:      # centre front/back -> shoulder-neck point
        return bez((0, nd), (nx * 0.45, nd), (nx, 0.55 * nd), (nx, 0))

    def armhole(back: bool) -> list[Pt]:  # shoulder point -> underarm
        k = 0.12 if back else 0.18
        dxe = max(hw - sx, 0.3 * dy)
        return bez((sx, drop), (sx - k * dy, drop + 0.38 * dy), (hw - 0.55 * dxe, A - 0.06 * dy), (hw, A))

    def bodice(back: bool) -> tuple[Piece, list[Pt]]:
        nd = Db if back else Df
        nk, ah = neck(nd), armhole(back)
        stitch = nk + ah + [(hx, L), (0, L)]
        t = (ha - sa) / (L - A)           # extend side seam so hem allowance is ha
        ext = nk + ah + [(hx + (hx - hw) * t, L + ha - sa), (0, L + ha - sa)]
        nots = [notch(ah, f, stitch, tick) for f in ((0.47, 0.53) if back else (0.5,))]
        name = "Back Bodice" if back else "Front Bodice"
        return Piece(
            name, "Cut 1 on fold", offset_cut(ext, sa, clip_x=0), stitch,
            fold=[(0, nd), (0, L)], grain=[(3, A + 4), (3, L - 6)],
            notches=[n for n in nots if n],
            texts=[(6, A + 6, 1.1, name.upper(), "start"), (6, A + 7.6, 0.8, "CUT 1 ON FOLD", "start"),
                   (6, A + 8.8, 0.7, f"Size {label} / {fit}", "start")],
        ), ah

    front, ahf = bodice(False)
    back, ahb = bodice(True)
    lf, lb = plen(ahf), plen(ahb)

    # Sleeve: solve cap height so the cap is armhole length + ease
    ease = 1.5 if stretch < 15 else (1.0 if stretch < 30 else 0.5)
    target = lf + lb + ease
    hB = B / 2

    def cap(H: float) -> list[Pt]:
        return bez((-hB, H), (-hB * 0.78, H * 0.55), (-hB * 0.40, 0), (0, 0))

    if 2 * plen(cap(0.5)) > target + 0.2:
        return [], {}, [f"bicep_circumference {B:g} cm is too wide for this armhole ({lf + lb:.1f} cm round). "
                        f"Reduce it to about {target - 1:.0f} cm or less, or increase chest/body length."], warns
    lo, hi = 0.5, 40.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if 2 * plen(cap(mid)) < target else (lo, mid)
    H = (lo + hi) / 2
    if SL < H + 2.5:
        return [], {}, [f"sleeve_length {SL:g} cm is too short: the sleeve cap alone is {H:.1f} cm high for this armhole. "
                        f"Use at least {H + 2.5:.1f} cm."], warns

    hh = B * {"slim": 0.90, "regular": 0.95, "oversized": 1.0}[fit] / 2   # sleeve hem half-width
    left = cap(H)
    right = [(-x, y) for x, y in reversed(left)]
    s_stitch = left + right[1:] + [(hh, SL), (-hh, SL)]
    t = (ha - sa) / (SL - H)
    ey = SL + ha - sa
    ext = left + right[1:] + [(hh - (hB - hh) * t, ey), (-hh + (hB - hh) * t, ey)]
    mid = (H + SL) / 2
    s_nots = [notch(left, f, s_stitch, tick) for f in (0.5,)] + \
             [notch(right, f, s_stitch, tick) for f in (0.47, 0.53)] + [[(0, 0), (0, -tick)]]
    sleeve = Piece(
        "Sleeve", "Cut 2 (mirrored pair)", offset_cut(ext, sa), s_stitch,
        grain=[(0, H + 1), (0, SL - 2.5)] if SL - 2.5 > H + 4 else None,
        notches=[n for n in s_nots if n],
        texts=[(0, mid - 0.6, 1.1, "SLEEVE", "middle"), (0, mid + 0.6, 0.8, "CUT 2 (L + R)", "middle"),
               (0, mid + 1.6, 0.6, "1 notch = front, 2 = back", "middle")],
    )

    # Neckband: stretched shorter than the opening according to fabric stretch
    opening = 2 * (plen(neck(Df)) + plen(neck(Db)))
    ratio = 1 - min(max(stretch / 100 * 0.55, 0.05), 0.25)
    band = opening * ratio
    Lc, Hc = band + 2 * sa, 2 * fw + 2 * sa
    nb = Piece(
        "Neckband", "Cut 1, fold lengthwise",
        [(0, 0), (Lc, 0), (Lc, Hc), (0, Hc)], [(sa, sa), (Lc - sa, sa), (Lc - sa, Hc - sa), (sa, Hc - sa)],
        fold=[(0, Hc / 2), (Lc, Hc / 2)], grain=[(sa + 3, Hc * 0.25), (Lc - sa - 3, Hc * 0.25)],
        notches=[[(sa + q * band, 0), (sa + q * band, tick)] for q in (0.25, 0.5, 0.75)],
        texts=[(Lc / 2, Hc * 0.8, 0.8, f"NECKBAND  |  CUT 1  |  stretch along length", "middle")],
    )
    if stretch < 15 and opening < 56:
        warns.append(f"Neck opening is only {opening:.1f} cm round. Rigid fabric needs about 56 cm or more to pass a head: "
                     "widen neck_width or deepen the front drop, or add a placket.")

    derived = {
        "armhole_depth_cm": round(A, 1), "armhole_length_front_back_cm": [round(lf, 1), round(lb, 1)],
        "sleeve_cap_height_cm": round(H, 1), "sleeve_cap_ease_cm": ease,
        "neck_opening_cm": round(opening, 1), "neckband_stitched_length_cm": round(band, 1),
        "neckband_ratio": round(ratio, 2),
    }
    return [front, back, sleeve, nb], derived, [], warns


def layout(pieces: list[Piece], max_w: float = 100.0, gap: float = 3.0, margin: float = 2.0):
    """Shelf-pack pieces onto one sheet. Returns (placed pieces, sheet width, sheet height)."""
    placed, x, y, row_h, right = [], margin, margin + 1.5, 0.0, 0.0
    for pc in pieces:
        xs, ys = [p[0] for p in pc.cut], [p[1] for p in pc.cut]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if x > margin and x + w > margin + max_w:
            x, y, row_h = margin, y + row_h + gap, 0.0
        placed.append(pc.moved(x - min(xs), y - min(ys)))
        x += w + gap
        row_h = max(row_h, h)
        right = max(right, x - gap)
    return placed, right + margin, y + row_h + margin
