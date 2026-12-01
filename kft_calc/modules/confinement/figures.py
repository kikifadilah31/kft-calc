"""
Ilustrasi notasi input confinement pier bundar (SVG, untuk UI).

Mengikuti definisi di core: diameter inti d_c = D - 2 cover, yaitu diameter
sampai sisi luar spiral (cover diukur ke sisi luar spiral). Spasi s adalah
hasil hitungan, bukan input.
"""

from __future__ import annotations

from kft_calc.shared.svg import C_BLUE, C_GREY, C_STEEL, CONCRETE, INK, _n, _Svg


def fig_input_confinement(D: float, cover: float, d_sp: float) -> str:
    """Penampang pier (D, cover, d_c, d_sp) dan tampak samping spiral."""
    dc = D - 2 * cover
    width, height = 820.0, 460.0
    s = _Svg(width, height)

    # ── Penampang ──
    R = 150.0
    k = R / (D / 2)
    cx, cy = 230.0, 210.0
    s.add(f"<circle cx='{cx}' cy='{cy}' r='{R:.1f}' fill='{CONCRETE}' "
          f"stroke='{INK}' stroke-width='1.4'/>")
    r_out = dc / 2 * k
    sw = max(d_sp * k, 1.5)
    s.add(f"<circle cx='{cx}' cy='{cy}' r='{r_out - sw / 2:.1f}' fill='none' "
          f"stroke='{C_STEEL}' stroke-width='{sw:.1f}'/>")
    s.add(f"<circle cx='{cx}' cy='{cy}' r='{r_out:.1f}' fill='none' "
          f"stroke='{C_BLUE}' stroke-width='1' stroke-dasharray='6,4'/>")
    s.dim_h(cx - R, cx + R, cy + R + 26, f"D = {_n(D)}", above=False, size=10)
    s.dim_h(cx - r_out, cx + r_out, cy - 18, f"d_c = {_n(dc)}", size=10,
            color=C_BLUE)
    s.dim_h(cx + r_out, cx + R, cy + 20, "", size=9)
    s.text(cx + R + 8, cy + 26, f"cover = {_n(cover)}", "start", 10)
    s.text(cx + R + 8, cy - 40, f"d_sp = {_n(d_sp)} (spiral)", "start", 10, C_STEEL)
    s.line(cx + R + 6, cy - 44, cx + r_out - sw / 2 + 2, cy - 44 + 10, C_STEEL, 0.8)
    s.text(cx, 30, "Penampang (satuan mm)", size=12, color=C_BLUE)

    # ── Tampak samping ──
    X, Y, W, H = 560.0, 60.0, 120.0, 270.0
    s.rect(X, Y, W, H, fill=CONCRETE, stroke=INK, width=1.2)
    m = cover / D * W
    s.line(X + m, Y, X + m, Y + H, C_BLUE, 0.8, dash="5,4")
    s.line(X + W - m, Y, X + W - m, Y + H, C_BLUE, 0.8, dash="5,4")
    pitch = 34.0
    y = Y + 16
    while y < Y + H - 6:
        s.line(X + m, y, X + W - m, y - 10, C_STEEL, 2.0)
        y += pitch
    s.dim_v(X + W + 16, Y + 16, Y + 16 + pitch, "s", "right", 11, C_STEEL)
    s.text(X + W / 2, Y - 14, "Tampak samping", size=11, color=C_BLUE)
    s.text(X + W / 2, Y + H + 22, "s = spasi spiral (hasil hitungan)", size=10)

    s.text(40, height - 28, "d_c = D - 2 cover: diameter inti sampai sisi luar spiral "
           "(garis putus biru). Cover diukur dari muka beton ke sisi luar spiral.",
           "start", 10, C_GREY)
    return s.render()
