"""
Ilustrasi notasi input punching shear pilecap (SVG, untuk UI).

Mengikuti gambar acuan `references/reference_for_pilecap_punching_shear/
Punching.jpg`: tiang bundar diganti persegi ekuivalen c_1 = c_2 = sqrt(A);
a_1, a_2 diukur dari tepi pilecap ke muka persegi ekuivalen; penampang
kritis berjarak d_v/2 dari muka persegi. Panjang b_o diambil dari fungsi core
yang sama dengan perhitungan.
"""

from __future__ import annotations

import math

from kft_calc.modules.punching_shear.core import PilePosition, _calculate_b_o
from kft_calc.shared.svg import C_BLUE, C_GREY, C_TENDON, CONCRETE, INK, _n, _Svg

C_CRIT = "#0097a7"  # penampang kritis
C_EQ = "#c0392b"  # persegi ekuivalen

_POSITION_LABEL = {
    PilePosition.CORNER: "Tiang sudut: dua tepi bebas (kiri dan atas)",
    PilePosition.EDGE: "Tiang tepi: satu tepi bebas (kiri)",
    PilePosition.INNER: "Tiang dalam: penampang kritis keliling penuh",
}


def fig_input_punching(D: float, t: float, cover: float, a_1: float, a_2: float,
                       position: PilePosition | str) -> str:
    """Denah tiang + penampang kritis dan potongan tebal pilecap."""
    position = PilePosition(position)
    c = math.sqrt(0.25 * math.pi * D**2)
    dv = t - cover
    width, height = 900.0, 500.0
    s = _Svg(width, height)

    # ── Denah ──
    used_a1 = position in (PilePosition.CORNER, PilePosition.EDGE)
    used_a2 = position == PilePosition.CORNER
    ox = a_1 if used_a1 else dv  # jarak tepi gambar ke muka persegi (mm)
    oy = a_2 if used_a2 else (dv if position == PilePosition.INNER else c)
    span_x = ox + c + dv / 2 + max(0.35 * dv, 300.0)
    span_y = oy + c + dv / 2 + max(0.35 * dv, 300.0)
    if position == PilePosition.INNER:
        span_x = span_y = 2 * dv + c
    k = min(470.0 / span_x, 330.0 / span_y)
    X0, Y0 = 120.0, 70.0

    def P(x: float, y: float) -> tuple[float, float]:
        return X0 + x * k, Y0 + y * k

    s.rect(X0, Y0, span_x * k, span_y * k, fill=CONCRETE, stroke="none")
    # Tepi bebas pilecap (garis tebal)
    if position in (PilePosition.CORNER, PilePosition.EDGE):
        s.line(X0, Y0, X0, Y0 + span_y * k, INK, 2.4)
    if position == PilePosition.CORNER:
        s.line(X0, Y0, X0 + span_x * k, Y0, INK, 2.4)

    px0 = ox if position != PilePosition.INNER else (span_x - c) / 2
    py0 = oy if position != PilePosition.INNER else (span_y - c) / 2
    cx, cy = P(px0 + c / 2, py0 + c / 2)
    s.add(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{D / 2 * k:.1f}' fill='white' "
          f"stroke='{INK}' stroke-width='1.2'/>")
    s.rect(*P(px0, py0), c * k, c * k, stroke=C_EQ, width=2.0)

    # Penampang kritis (d_v/2 dari muka persegi)
    xr, yb = px0 + c + dv / 2, py0 + c + dv / 2
    xl, yt = px0 - dv / 2, py0 - dv / 2
    if position == PilePosition.CORNER:
        pts = [(xr, 0), (xr, yb), (0, yb)]
    elif position == PilePosition.EDGE:
        pts = [(0, yt), (xr, yt), (xr, yb), (0, yb)]
    else:
        pts = [(xl, yt), (xr, yt), (xr, yb), (xl, yb), (xl, yt)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        s.line(*P(x1, y1), *P(x2, y2), C_CRIT, 2.0, dash="9,5")

    # Garis ukur arah 1 (atas) dan arah 2 (kiri)
    ytop = Y0 - 22
    if used_a1:
        s.dim_h(*[P(0, 0)[0], P(px0, 0)[0]], ytop, f"a_1 = {_n(a_1)}", size=10)
    s.dim_h(P(px0, 0)[0], P(px0 + c, 0)[0], ytop, f"c_1 = {_n(c)}", size=10,
            color=C_EQ)
    s.dim_h(P(px0 + c, 0)[0], P(xr, 0)[0], ytop, "d_v/2", size=10, color=C_CRIT)
    xleft = X0 - 18
    if used_a2:
        s.dim_v(xleft, P(0, 0)[1], P(0, py0)[1], f"a_2 = {_n(a_2)}", "left", 10)
    s.dim_v(xleft, P(0, py0)[1], P(0, py0 + c)[1], f"c_2 = {_n(c)}", "left", 10,
            C_EQ)
    s.dim_v(xleft, P(0, py0 + c)[1], P(0, yb)[1], "d_v/2", "left", 10, C_CRIT)
    s.text(cx, cy + 4, f"D = {_n(D)}", size=10)

    b_o = _calculate_b_o(c, c, dv, a_1, a_2, position)
    ly = Y0 + span_y * k + 30
    s.text(X0, ly, _POSITION_LABEL[position], "start", 10, C_BLUE)
    s.text(X0, ly + 18, f"Penampang kritis (garis putus): b_o = {_n(b_o)} mm",
           "start", 10, C_CRIT)
    s.text(X0, ly + 36, "Persegi merah: tiang bundar diganti persegi ekuivalen "
           "c_1 = c_2 = √A", "start", 10, C_EQ)
    unused = [n for n, u in (("a_1", used_a1), ("a_2", used_a2)) if not u]
    if unused:
        s.text(X0, ly + 54, f"{' dan '.join(unused)} tidak dipakai untuk posisi ini.",
               "start", 10, C_GREY)

    # ── Potongan tebal pilecap ──
    Xs, Ys = 630.0, 110.0
    ks = 220.0 / max(t, 1.0)
    w = 150.0
    s.rect(Xs, Ys, w, t * ks, fill=CONCRETE, stroke=INK, width=1.2)
    pile_w = min(70.0, w * 0.5)
    s.rect(Xs + (w - pile_w) / 2, Ys + t * ks, pile_w, 40, fill="white",
           stroke=INK, width=1.0)
    yr = Ys + dv * ks
    s.line(Xs + 8, yr, Xs + w - 8, yr, C_TENDON, 1.6)
    s.text(Xs + w / 2, yr - 5, "tulangan", size=9, color=C_TENDON)
    s.dim_v(Xs - 14, Ys, Ys + t * ks, f"t = {_n(t)}", "left", 10)
    s.dim_v(Xs + w + 14, Ys, yr, f"d_v = {_n(dv)}", "right", 10, C_CRIT)
    s.dim_v(Xs + w + 14, yr, Ys + t * ks, f"cover = {_n(cover)}", "right", 9)
    s.text(Xs + w / 2, Ys + t * ks + 58, "tiang", size=10)
    s.text(Xs + w / 2, Ys - 14, "Potongan", size=11, color=C_BLUE)
    s.text(Xs + w / 2, Ys + t * ks + 78, "d_v = t - cover", size=10)

    s.text(X0, 22, "Denah (satuan mm)", "start", 12, C_BLUE)
    return s.render()
