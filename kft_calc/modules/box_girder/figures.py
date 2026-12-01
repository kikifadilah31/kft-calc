"""
Gambar ilustrasi dinamis (SVG) untuk laporan dan UI box girder.

Setiap fungsi menerima input dan output perhitungan, lalu menggambar
penampang sesuai dimensi aktual dengan label simbol dan nilai. Tidak ada
kalkulasi rekayasa di sini selain skala gambar dan perkalian sederhana untuk
label gaya.

Aturan string SVG: atribut memakai kutip tunggal, tanpa kutip ganda, garis
miring terbalik, atau baris baru, agar aman disisipkan ke string Typst
`image(bytes("..."), format: "svg")`.
"""

import math
import re
from xml.sax.saxutils import escape

from kft_calc.modules.box_girder.core import (
    BoxGirderInput,
    BoxGirderOutput,
    MomentSign,
    box_geometry,
)

FONT = "DejaVu Sans, Arial, sans-serif"
INK = "#222"
CONCRETE = "#d9dee5"
C_TENDON = "#c0392b"
C_STEEL = "#2e7d32"
C_BLUE = "#1f5fa8"
C_GREY = "#777"
FS = 1.3  # Faktor ukuran huruf


# ─── SVG BUILDER ────────────────────────────────────────────────────────────


def _sub(text: str) -> str:
    """Ubah `X_abc` menjadi subscript; teks lain di-escape."""
    parts = re.split(r"(_[A-Za-z0-9,\.ℓ]+)", text)
    out = []
    for p in parts:
        if p.startswith("_") and len(p) > 1:
            out.append(
                "<tspan baseline-shift='sub' font-size='75%'>"
                f"{escape(p[1:])}</tspan>"
            )
        else:
            out.append(escape(p))
    return "".join(out)


def _n(x: float, d: int = 0) -> str:
    return f"{x:.{d}f}"


class _Svg:
    def __init__(self, width: float, height: float):
        self.w = width
        self.h = height
        self.items: list[str] = []

    def add(self, s: str) -> None:
        self.items.append(s)

    def line(self, x1, y1, x2, y2, color=INK, width=1.0, dash=None,
             arrow_start=False, arrow_end=False) -> None:
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        if arrow_start:
            extra += " marker-start='url(#arr)'"
        if arrow_end:
            extra += " marker-end='url(#arr)'"
        self.add(
            f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' "
            f"stroke='{color}' stroke-width='{width}'{extra}/>"
        )

    def rect(self, x, y, w, h, fill="none", stroke=INK, width=1.2,
             dash=None, opacity=None) -> None:
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        if opacity is not None:
            extra += f" fill-opacity='{opacity}'"
        self.add(
            f"<rect x='{x:.1f}' y='{y:.1f}' width='{max(w, 0):.1f}' "
            f"height='{max(h, 0):.1f}' fill='{fill}' stroke='{stroke}' "
            f"stroke-width='{width}'{extra}/>"
        )

    def poly(self, pts, fill=CONCRETE, stroke=INK, width=1.4, dash=None,
             opacity=None) -> None:
        s = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        if opacity is not None:
            extra += f" fill-opacity='{opacity}'"
        self.add(
            f"<polygon points='{s}' fill='{fill}' stroke='{stroke}' "
            f"stroke-width='{width}'{extra}/>"
        )

    def circle(self, cx, cy, r, fill=INK, stroke="none") -> None:
        self.add(
            f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{r:.1f}' fill='{fill}' "
            f"stroke='{stroke}'/>"
        )

    def text(self, x, y, t, anchor="middle", size=12, color=INK,
             italic=False, rotate=None, raw=False) -> None:
        """Teks; `_x` menjadi subscript kecuali raw=True (nama kolom apa adanya)."""
        extra = " font-style='italic'" if italic else ""
        if rotate is not None:
            extra += f" transform='rotate({rotate} {x:.1f} {y:.1f})'"
        self.add(
            f"<text x='{x:.1f}' y='{y:.1f}' font-family='{FONT}' "
            f"font-size='{size * FS:.1f}' text-anchor='{anchor}' fill='{color}'{extra}>"
            f"{escape(t) if raw else _sub(t)}</text>"
        )

    def dim_h(self, x1, x2, y, label, above=True, size=11, color=INK,
              raw=False) -> None:
        """Garis ukur horizontal dengan label."""
        self.line(x1, y, x2, y, color, 0.9, arrow_start=True, arrow_end=True)
        self.text((x1 + x2) / 2, y - 5 if above else y + 14, label, size=size,
                  color=color, raw=raw)

    def dim_v(self, x, y1, y2, label, side="right", size=11, color=INK,
              raw=False) -> None:
        """Garis ukur vertikal dengan label di samping."""
        self.line(x, y1, x, y2, color, 0.9, arrow_start=True, arrow_end=True)
        if side == "right":
            self.text(x + 5, (y1 + y2) / 2 + 4, label, "start", size, color,
                      raw=raw)
        else:
            self.text(x - 5, (y1 + y2) / 2 + 4, label, "end", size, color, raw=raw)

    def render(self) -> str:
        defs = (
            "<defs>"
            "<marker id='arr' viewBox='0 0 10 10' refX='9' refY='5' "
            "markerWidth='6' markerHeight='6' orient='auto-start-reverse'>"
            f"<path d='M0,0 L10,5 L0,10 z' fill='{INK}'/></marker>"
            "<pattern id='hat' width='7' height='7' patternUnits='userSpaceOnUse' "
            "patternTransform='rotate(45)'><line x1='0' y1='0' x2='0' y2='7' "
            "stroke='#999' stroke-width='1.3'/></pattern>"
            "</defs>"
        )
        body = "".join(self.items)
        return (
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{self.w:.0f}' "
            f"height='{self.h:.0f}' viewBox='0 0 {self.w:.0f} {self.h:.0f}'>"
            f"{defs}<rect width='100%' height='100%' fill='white'/>{body}</svg>"
        )


def _box_outline(s: _Svg, inp: BoxGirderInput, x0: float, y0: float,
                 k: float, kx: float | None = None) -> dict:
    """Gambar penampang box (web vertikal atau miring) dari box_geometry.

    k: skala vertikal (px/mm); kx: skala horizontal (bawaan = k, berskala).
    Kembalikan koordinat gambar; xl/xr = muka luar web di serat bawah,
    wl(y)/wr(y) = muka luar web pada kedalaman y (mm), tw = lebar horizontal web.
    """
    kx = k if kx is None else kx
    geo = box_geometry(inp)

    def P(x: float, y: float) -> tuple[float, float]:
        return x0 + x * kx, y0 + y * k

    s.poly([P(*pt) for pt in geo["outer"]])
    s.poly([P(*pt) for pt in geo["void"]], fill="white")
    H = inp.h * k
    return {
        "W": inp.b_top * kx, "H": H, "x0": x0, "y0": y0, "k": k, "kx": kx,
        "tt": inp.t_top * k, "tb": inp.t_bot * k, "tw": geo["t_h"] * kx,
        "xl": x0 + geo["x_left"](inp.h) * kx, "xr": x0 + geo["x_right"](inp.h) * kx,
        "wl": lambda y: x0 + geo["x_left"](y) * kx,
        "wr": lambda y: x0 + geo["x_right"](y) * kx,
        "P": P, "geo": geo,
    }


# ─── GAMBAR 1: PENAMPANG ────────────────────────────────────────────────────


def _draw_tendons(s: "_Svg", inp: BoxGirderInput, g: dict, y0: float,
                  k: float) -> None:
    """Tendon multi-layer pada y_p (serat atas).

    Tendon dengan x_p (dari centerline box) digambar pada posisi sebenarnya.
    Tanpa x_p: skematis, tendon berlabel _L_/_R_ di sisi kiri/kanan; di zona
    web pada web, di zona pelat tersebar di dalam sel dekat web.
    """
    xc = g["x0"] + g["W"] / 2
    for td in inp.tendons:
        if td.x_p is not None:
            s.circle(xc + td.x_p * g["kx"], y0 + td.y_p * k, 3.0, C_TENDON)
    levels: dict[float, list] = {}
    for td in inp.tendons:
        if td.x_p is None:
            levels.setdefault(round(td.y_p, 6), []).append(td)
    for y_mm, tds in levels.items():
        y = y0 + y_mm * k
        left = [td for td in tds if "_R" not in td.id.upper()]
        right = [td for td in tds if "_R" in td.id.upper()]
        if not right:  # tanpa penanda sisi: bagi dua
            half = (len(left) + 1) // 2
            left, right = left[:half], left[half:]
        in_web = inp.t_top < y_mm < inp.h - inp.t_bot
        xl_in = g["wl"](y_mm) + g["tw"] / 2
        xr_in = g["wr"](y_mm) - g["tw"] / 2
        span = (xr_in - xl_in) * 0.38
        for side, group in ((1, left), (-1, right)):
            n = len(group)
            for j in range(n):
                base = xl_in if side == 1 else xr_in
                if in_web:
                    dx = (j - (n - 1) / 2) * 5.0
                else:
                    dx = side * (span * j / max(n - 1, 1))
                s.circle(base + dx, y, 3.0, C_TENDON)


def fig_section(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Penampang ideal berskala dengan dimensi input, tendon, A_s, dan duct."""
    width = 760.0
    k = min(500.0 / inp.b_top, 230.0 / inp.h)
    x0 = 135 + (500 - inp.b_top * k) / 2
    y0 = 70.0
    s = _Svg(width, y0 + inp.h * k + 150)
    g = _box_outline(s, inp, x0, y0, k)
    pos = inp.moment_sign == MomentSign.POSITIVE
    yt, yb = y0, y0 + g["H"]

    def y_of_comp(d: float) -> float:
        """Koordinat y untuk jarak d dari serat tekan."""
        return yt + d * k if pos else yb - d * k

    # Serat tekan / tarik
    top_lab = "serat tekan terluar" if pos else "serat tarik terluar"
    bot_lab = "serat tarik terluar" if pos else "serat tekan terluar"
    s.text(g["x0"] - 8, yt + 4, top_lab, "end", 10, C_GREY)
    s.text(g["x0"] - 8, yb + 4, bot_lab, "end", 10, C_GREY)

    # Duct di web (tengah tinggi web)
    y_mid = (inp.t_top + inp.h - inp.t_bot) / 2  # mm
    ym = y0 + y_mid * k
    if inp.d_duct > 0:
        r = max(inp.d_duct * k / 2, 2.0)
        for xc in (g["wl"](y_mid) + g["tw"] / 2, g["wr"](y_mid) - g["tw"] / 2):
            s.circle(xc, ym, r, fill="white", stroke=INK)

    # Tendon (titik berat) dan A_s pada sisi tarik
    y_ps = y_of_comp(res.section.d_p)
    y_s = y_of_comp(inp.d_s)
    if pos:
        xs_t = [g["xl"] + g["tw"] * 0.5 + i * (g["xr"] - g["xl"] - g["tw"]) / 5
                for i in range(6)]
        xa1, xa2 = g["xl"] + 4, g["xr"] - 4
    else:
        yt_mm = inp.t_top
        xlw, xrw = g["wl"](yt_mm), g["wr"](yt_mm)
        cell_w = xrw - xlw
        xs_t = [xlw + g["tw"] / 2 + d for d in (-cell_w * 0.12, 0, cell_w * 0.12)]
        xs_t += [xrw - g["tw"] / 2 + d for d in (-cell_w * 0.12, 0, cell_w * 0.12)]
        xa1, xa2 = g["x0"] + 4, g["x0"] + g["W"] - 4
    if inp.tendons:
        _draw_tendons(s, inp, g, y0, k)
    elif inp.tendons is None:
        for x in xs_t:
            s.circle(x, y_ps, 4.2, C_TENDON)
    if inp.A_s > 0:
        n = 14
        for i in range(n):
            s.circle(xa1 + i * (xa2 - xa1) / (n - 1), y_s, 2.2, C_STEEL)

    # Dimensi
    s.dim_h(g["x0"], g["x0"] + g["W"], y0 - 30, f"b_atas = {_n(inp.b_top)} mm")
    s.dim_h(g["xl"], g["xr"], yb + 26, f"b_bawah = {_n(inp.b_bot)} mm",
            above=False)
    xr_dim = g["x0"] + g["W"] + 22
    s.dim_v(xr_dim, yt, yb, f"h = {_n(inp.h)} mm")
    s.dim_v(g["x0"] + 14, yt, yt + g["tt"], "")
    s.text(g["x0"] + 20, yt + g["tt"] + 14, f"t_atas = {_n(inp.t_top)}", "start",
           10)
    s.dim_v(g["xl"] - 14, yb - g["tb"], yb, f"t_bawah = {_n(inp.t_bot)}", "left",
            10)
    xlw = g["wl"](y_mid)
    s.dim_h(xlw, xlw + g["tw"], ym - 18, "")
    s.text(xlw + g["tw"] + 4, ym - 22, f"t_web = {_n(inp.t_web)} (⊥ web)", "start",
           10)
    geo = g["geo"]
    if abs(geo["psi"]) > 1e-6:
        s.text(xlw + g["tw"] + 4, ym - 6, f"ψ = {abs(math.degrees(geo['psi'])):.2f}°",
               "start", 10, C_BLUE)
    if geo["b_cant"] > 1:
        s.dim_h(g["x0"], g["wl"](0.0), y0 - 8, f"b_kant = {_n(geo['b_cant'])}",
                size=9)

    # d_p dan d_s dari serat tekan (sisi kanan, di dalam sel)
    xd = (g["xl"] + g["xr"]) / 2 + (g["xr"] - g["xl"]) * 0.3
    yc = yt if pos else yb
    s.dim_v(xd, min(yc, y_ps), max(yc, y_ps), f"d_p = {_n(res.section.d_p)}",
            "left", 10, C_TENDON)
    if inp.A_s > 0:
        xd2 = xd - 92
        s.dim_v(xd2, min(yc, y_s), max(yc, y_s), f"d_s = {_n(inp.d_s)}", "left",
                10, C_STEEL)

    # Legenda
    ly = yb + 58
    s.circle(70, ly, 4.5, C_TENDON)
    if inp.tendons is not None and not inp.tendons:
        tendon_lab = "Tanpa tendon: penampang beton bertulang"
    elif inp.tendons:
        n_lv = len({round(td.y_p, 6) for td in inp.tendons})
        tendon_lab = (f"Tendon: {len(inp.tendons)} tendon ({n_lv} level y_p), "
                      f"A_ps = {_n(res.section.A_ps)} mm², titik berat y_p,c = "
                      f"{_n(res.section.y_p_c)} mm dari serat atas")
    else:
        tendon_lab = (f"Tendon: {inp.n_strands} strand, A_ps = "
                      f"{_n(res.section.A_ps)} mm², titik berat y_ps = "
                      f"{_n(inp.y_ps)} mm dari serat tarik")
    s.text(80, ly + 4, tendon_lab, "start", 11)
    s.circle(70, ly + 20, 3, C_STEEL)
    s.text(80, ly + 24,
           f"Tulangan non-prategang sisi tarik A_s = {_n(inp.A_s)} mm²", "start", 11)
    if inp.d_duct > 0:
        s.circle(70, ly + 40, 4, "white", INK)
        s.text(80, ly + 44,
               f"Duct di web, φ_duct = {_n(inp.d_duct)} mm "
               f"({'grouted' if inp.duct_grouted else 'ungrouted'})",
               "start", 11)
    s.text(width / 2, 20,
           "Momen positif (flens atas tertekan)" if pos
           else "Momen negatif (pelat bawah tertekan)", size=12, color=C_BLUE)
    return s.render()


# ─── GAMBAR 2: LENTUR ───────────────────────────────────────────────────────


def fig_flexure(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Zona tekan, diagram regangan, blok Whitney, dan gaya dalam."""
    f = res.flexure
    sec = res.section
    pos = inp.moment_sign == MomentSign.POSITIVE
    H = 240.0
    k = H / inp.h  # Skala vertikal
    y0 = 50.0
    s = _Svg(780, y0 + H + 70)

    def Y(d: float) -> float:
        return y0 + d * k if pos else y0 + H - d * k

    # (a) Penampang skematis (lebar tidak berskala)
    xa, Wa = 30.0, 200.0
    kw = Wa / inp.b_top
    # Penampang digambar tegak; Y(d) memetakan jarak dari serat tekan.
    g = _box_outline(s, inp, xa, y0, k, kw)
    geo = g["geo"]
    xl, xr = g["xl"], g["xr"]
    tw = g["tw"]

    def web_x(y_mm: float) -> tuple[float, float]:
        """Muka luar web kiri/kanan (px) pada kedalaman y dari serat atas."""
        return g["wl"](y_mm), g["wr"](y_mm)

    # Zona tekan (blok Whitney setinggi a)
    shade = "#a9c8ee"
    a, hf = f.a, sec.hf
    ya = min(a, hf)
    if pos:
        s.rect(xa, Y(0), Wa, ya * k, fill=shade, stroke="none", opacity=0.85)
        web_range = (hf, a)  # kedalaman dari serat atas
    else:
        y1, y2 = inp.h - ya, inp.h
        (l1, r1), (l2, r2) = web_x(y1), web_x(y2)
        s.poly([(l1, y0 + y1 * k), (r1, y0 + y1 * k), (r2, y0 + y2 * k),
                (l2, y0 + y2 * k)], fill=shade, stroke="none", opacity=0.85)
        web_range = (inp.h - a, inp.h - hf)
    if a > hf:
        y1, y2 = web_range
        (l1, r1), (l2, r2) = web_x(y1), web_x(y2)
        for (p1, p2, sgn) in ((l1, l2, 1), (r1, r2, -1)):
            s.poly([(p1, y0 + y1 * k), (p1 + sgn * tw, y0 + y1 * k),
                    (p2 + sgn * tw, y0 + y2 * k), (p2, y0 + y2 * k)],
                   fill=shade, stroke="none", opacity=0.85)
    del geo
    # Garis netral dan a
    s.line(xa - 8, Y(f.c), xa + Wa + 8, Y(f.c), C_TENDON, 1.2, dash="5 3")
    s.text(xa - 10, Y(f.c) + 4, "c", "end", 11, C_TENDON, italic=True)
    # Tendon & A_s
    y_tendon_mm = sec.d_p if pos else inp.h - sec.d_p
    lt, rt = web_x(y_tendon_mm)
    if sec.A_ps > 0:
        for x in (lt + tw / 2, rt - tw / 2, (lt + rt) / 2):
            s.circle(x, Y(sec.d_p), 3.5, C_TENDON)
    if f.As_used > 0:
        s.circle((xl + xr) / 2 + 22, Y(inp.d_s), 2.5, C_STEEL)
        s.circle((xl + xr) / 2 - 22, Y(inp.d_s), 2.5, C_STEEL)
    s.text(xa + Wa / 2, y0 - 22, "(a) Penampang dan daerah tekan", size=11)
    s.text(xa + Wa / 2, y0 + H + 22,
           f"b = {_n(sec.b_comp)}, h_f = {_n(sec.hf)}, b_w = {_n(sec.b_w)} mm",
           size=10)
    s.text(xa + Wa / 2, y0 + H + 38,
           "penampang persegi (a ≤ h_f)" if f.is_rectangular
           else "penampang T (a > h_f)",
           size=10, color=C_BLUE)

    # (b) Diagram regangan
    xb = 340.0
    s.line(xb, y0 - 4, xb, y0 + H + 4, INK, 1.0)
    e_max = max(f.eps_t, 0.003)
    ke = 70.0 / e_max
    yc0, ycn, ydt = Y(0), Y(f.c), Y(sec.d_t)
    s.poly([(xb, yc0), (xb - 0.003 * ke, yc0), (xb, ycn)], fill="#cfe2f7",
           stroke=INK, width=0.8)
    s.poly([(xb, ycn), (xb, ydt), (xb + f.eps_t * ke, ydt)], fill="#fbe3cc",
           stroke=INK, width=0.8)
    s.text(xb, yc0 + (-8 if pos else 18), "ε_cu = 0.003", "middle", 10)
    s.text(xb + f.eps_t * ke + 4, ydt + 4, f"ε_t = {f.eps_t:.5f}", "start", 10)
    s.dim_v(xb - 30, min(yc0, ycn), max(yc0, ycn), f"c = {_n(f.c, 1)}", "left",
            10, C_TENDON)
    s.text(xb, y0 - 22, "(b) Regangan", size=11)

    # (c) Tegangan dan gaya
    xc = 600.0
    s.line(xc, y0 - 4, xc, y0 + H + 4, INK, 1.0)
    ya0, yaa = Y(0), Y(a)
    s.rect(xc - 36, min(ya0, yaa), 36, abs(yaa - ya0), fill="#cfe2f7", width=0.8)
    s.text(xc - 18, ya0 + (-8 if pos else 18),
           f"α_1 f'c = {res.material.alpha1 * inp.fc:.1f} MPa", "middle", 10)
    s.dim_v(xc - 44, min(ya0, yaa), max(ya0, yaa), f"a = {_n(a, 1)}", "left", 10)
    T_ps = sec.A_ps * f.fps / 1e3
    T_s = f.As_used * inp.fy / 1e3
    yC = Y(a / 2)
    s.line(xc + 60, yC, xc + 2, yC, C_TENDON, 1.6, arrow_end=True)
    s.text(xc + 64, yC + 4, f"C = {_n(T_ps + T_s)} kN", "start", 10)
    yT = Y(sec.d_p)
    if T_ps > 0:
        s.line(xc, yT, xc + 58, yT, C_BLUE, 1.6, arrow_end=True)
        s.text(xc + 64, yT + 4, f"T_ps = {_n(T_ps)} kN", "start", 10)
    if T_s > 0:
        yS = Y(inp.d_s)
        off = 14 if abs(yS - yT) < 12 else 0
        s.line(xc, yS, xc + 40, yS, C_STEEL, 1.4, arrow_end=True)
        s.text(xc + 64, yS + 4 + (off if pos else -off),
               f"T_s = {_n(T_s)} kN", "start", 10)
    s.dim_v(xc - 110, min(ya0, yT), max(ya0, yT), f"d_p = {_n(sec.d_p)}", "right",
            10, C_BLUE)
    s.text(xc + 40, y0 - 22, "(c) Tegangan dan gaya", size=11)
    s.text(390, y0 + H + 54,
           f"M_n = {_n(f.M_n, 1)} kN·m, φ = {f.phi:.3f}, M_r = {_n(f.M_r, 1)} kN·m",
           size=11, color=C_BLUE)
    return s.render()


# ─── GAMBAR 2b: KOMPATIBILITAS REGANGAN ─────────────────────────────────────


def _stagger(ys: list[float], gap: float, lo: float, hi: float) -> list[float]:
    """Posisi label vertikal tanpa tumpang tindih (urutan input dipertahankan)."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = [0.0] * len(ys)
    prev = -1e9
    for i in order:
        out[i] = max(ys[i], prev + gap)
        prev = out[i]
    over = max(out) - hi if out else 0.0
    if over > 0:  # geser seluruh tumpukan ke atas bila melewati batas bawah
        out = [max(y - over, lo) for y in out]
    return out


def fig_strain(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Kompatibilitas regangan: penampang, regangan per lapis, tegangan, gaya.

    Regangan total lapis baja = regangan awal (epsilon_pe + epsilon_de untuk
    tendon) + regangan akibat lentur Delta epsilon = 0.003 (d_i - c)/c.
    """
    sc = res.strain_compat
    if sc is None:
        return ""
    pos = inp.moment_sign == MomentSign.POSITIVE
    H = 280.0
    k = H / inp.h
    y0 = 70.0
    layers = sorted(sc.layers, key=lambda L: L.d)
    s = _Svg(900, y0 + H + 86)

    def Y(d: float) -> float:
        return y0 + d * k if pos else y0 + H - d * k

    def color(L) -> str:
        return C_TENDON if L.kind == "p" else C_STEEL

    # (a) Penampang skematis (lebar tidak berskala)
    xa, Wa = 24.0, 150.0
    g = _box_outline(s, inp, xa, y0, k, Wa / inp.b_top)
    yc, ya = Y(sc.c), Y(sc.a)
    xz1, xz2 = (xa, xa + Wa) if pos else (g["xl"], g["xr"])
    s.poly([(xz1, Y(0)), (xz2, Y(0)), (xz2, ya), (xz1, ya)],
           fill="#a9c8ee", stroke="none", opacity=0.6)
    s.line(xa - 6, yc, xa + Wa + 6, yc, C_TENDON, 1.2, dash="5 3")
    s.text(xa - 8, yc + 4, "c", "end", 10, C_TENDON, italic=True)
    xm = (g["xl"] + g["xr"]) / 2
    for L in layers:
        s.circle(xm, Y(L.d), 3.2 if L.kind == "p" else 2.4, color(L))
    s.text(xa + Wa / 2, y0 - 42, "(a) Penampang", size=11)

    # Label lapis (dipakai panel b dan c)
    ys = [Y(L.d) for L in layers]
    ly = _stagger(ys, 13.0, y0 - 6, y0 + H + 30)

    # (b) Regangan: Delta epsilon linear + regangan awal tendon
    xb = 300.0
    eps_tot = [L.eps for L in layers] + [abs(L.d_eps) for L in layers]
    e_max = max(max(eps_tot), 0.003)
    ke = 120.0 / e_max
    s.line(xb, y0 - 6, xb, y0 + H + 6, INK, 1.0)
    d_max = max(L.d for L in layers)
    de_max = 0.003 * (d_max - sc.c) / sc.c
    s.poly([(xb, Y(0)), (xb - 0.003 * ke, Y(0)), (xb, yc)], fill="#cfe2f7",
           stroke=INK, width=0.8)
    s.poly([(xb, yc), (xb, Y(d_max)), (xb + de_max * ke, Y(d_max))],
           fill="#fbe3cc", stroke=INK, width=0.8)
    s.text(xb + 6, Y(0) + (-6 if pos else 16), "ε_cu = 0.003", "start", 10)
    for L, yl in zip(layers, ly):
        y = Y(L.d)
        x1 = xb + L.d_eps * ke
        if L.kind == "p" and L.e0 > 0:
            s.line(x1, y, x1 + L.e0 * ke, y, C_TENDON, 2.2)  # regangan awal
        s.circle(xb + L.eps * ke, y, 2.4, color(L))
        xt = xb + 128
        s.line(xb + L.eps * ke + 3, y, xt - 2, yl, C_GREY, 0.5)
        s.text(xt, yl + 4, f"{L.eps * 1000:.3f}‰", "start", 9, color(L))
    s.dim_v(xb - 44, min(Y(0), yc), max(Y(0), yc), f"c = {_n(sc.c, 1)}", "left",
            10, C_TENDON)
    s.text(xb + 30, y0 - 42, "(b) Regangan baja ε_i", size=11)
    s.text(xb + 30, y0 - 28, "Δε = 0.003 (d_i - c)/c; tendon + ε_pe + ε_de",
           size=8.5, color=C_GREY)

    # (c) Tegangan baja
    xcs = 520.0
    f_max = max(abs(L.f) for L in layers)
    kf = 90.0 / f_max
    s.line(xcs, y0 - 6, xcs, y0 + H + 6, INK, 1.0)
    for L, yl in zip(layers, ly):
        y = Y(L.d)
        s.line(xcs, y, xcs + L.f * kf, y, color(L), 2.0)
        xt = xcs + 98
        s.line(xcs + L.f * kf + 2, y, xt - 2, yl, C_GREY, 0.5)
        s.text(xt, yl + 4, f"{_n(L.f, 0)} MPa", "start", 9, color(L))
    s.text(xcs + 40, y0 - 42, "(c) Tegangan f_i", size=11)

    # (d) Gaya
    xf = 735.0
    s.line(xf, y0 - 6, xf, y0 + H + 6, INK, 1.0)
    s.rect(xf - 30, min(Y(0), ya), 30, abs(ya - Y(0)), fill="#cfe2f7", width=0.8)
    yC = Y(sc.y_C)
    s.line(xf + 50, yC, xf + 2, yC, C_TENDON, 1.6, arrow_end=True)
    s.text(xf + 54, yC + 4, f"C = {_n(sc.C)} kN", "start", 10)
    T_p = sum(L.T for L in layers if L.kind == "p")
    T_s = sum(L.T for L in layers if L.kind == "s")
    for L in layers:
        s.line(xf, Y(L.d), xf + 30, Y(L.d), color(L), 1.2, arrow_end=True)
    yT = _stagger([Y(min(L.d for L in layers)) - 10, Y(d_max) + 10], 14.0,
                  y0 - 6, y0 + H + 30)
    s.text(xf + 46, yT[0] + 4, f"ΣT_ps = {_n(T_p)} kN", "start", 10, C_TENDON)
    if T_s:
        s.text(xf + 46, yT[1] + 4, f"T_s = {_n(T_s)} kN", "start", 10, C_STEEL)
    s.text(xf + 40, y0 - 42, "(d) Gaya", size=11)

    s.text(450, y0 + H + 52,
           f"C = ΣT = {_n(sc.T)} kN pada c = {_n(sc.c, 1)} mm ({sc.n_iter} iterasi); "
           f"M_n = {_n(sc.M_n, 1)} kN·m, φ = {sc.phi:.3f}, M_r = {_n(sc.M_r, 1)} kN·m",
           size=10.5, color=C_BLUE)
    s.text(450, y0 + H + 70,
           "Tinggi berskala, lebar skematis; titik merah = lapis tendon, hijau = "
           "tulangan non-prategang.", size=9, color=C_GREY)
    return s.render()


# ─── GAMBAR 3: GESER ────────────────────────────────────────────────────────


def fig_shear(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Tampak samping web (d_v, sengkang, sudut retak) dan potongan web."""
    sg, ss = res.shear_general, res.shear_segmental
    general = sg is not None
    H = 230.0
    k = H / inp.h
    y0 = 50.0
    s = _Svg(780, y0 + H + 70)
    pos = inp.moment_sign == MomentSign.POSITIVE

    # (a) Tampak samping satu web, skala seragam
    L = min(430.0, 1.9 * inp.h * k)
    xa = 110.0
    s.rect(xa, y0, L, H, fill=CONCRETE, width=1.4)
    tt, tb = inp.t_top * k, inp.t_bot * k
    s.line(xa, y0 + tt, xa + L, y0 + tt, C_GREY, 0.8, dash="4 3")
    s.line(xa, y0 + H - tb, xa + L, y0 + H - tb, C_GREY, 0.8, dash="4 3")
    # Sengkang
    sp = inp.s * k
    n = int(L / sp) if sp > 0 else 0
    step = sp if n <= 60 else L / 60
    x = xa + step / 2
    while x < xa + L:
        s.line(x, y0 + 6, x, y0 + H - 6, C_STEEL, 1.0)
        x += step
    # d_v dan sudut retak
    if general:
        dv, de, theta = sg.d_v, sg.d_e, sg.theta
        dv_lab = f"d_v = {_n(dv, 1)}"
    else:
        dv = de = ss.d
        theta = 45.0
        dv_lab = f"d = {_n(dv)}"
    yc = y0 if pos else y0 + H  # Serat tekan
    sign = 1 if pos else -1
    y_de = yc + sign * de * k
    y_dv_top = y_de - sign * dv * k
    s.line(xa, y_de, xa + L, y_de, C_TENDON, 1.0, dash="6 3")
    s.text(xa + L + 6, y_de + 4, f"d_e = {_n(de, 1)}", "start", 10, C_TENDON)
    s.dim_v(xa - 16, min(y_de, y_dv_top), max(y_de, y_dv_top), dv_lab,
            "left", 10, C_BLUE)
    t = math.tan(math.radians(theta))
    run = dv * k / t
    xm = xa + L / 2
    s.line(xm - run / 2, max(y_de, y_dv_top), xm + run / 2, min(y_de, y_dv_top),
           C_TENDON, 2.0)
    s.text(xm + run / 2 - 56, min(y_de, y_dv_top) + 14, f"θ = {theta:.1f}°",
           "end", 10, C_TENDON)
    # Spasi s
    s.dim_h(xa + step / 2, xa + step / 2 + step, y0 + H + 16, f"s = {_n(inp.s)}",
            above=False, size=10)
    s.text(xa + L / 2, y0 - 22,
           "(a) Elevasi web" if general
           else f"(a) Elevasi web (tipikal, {inp.n_webs} web)", size=11)

    # (b) Potongan web: prosedur umum ditinjau per web (b_v = t_web), prosedur
    # segmental untuk seluruh box (b_v = jumlah lebar semua web), jadi setiap
    # web digambar terpisah agar b_v tidak terbaca sebagai satu web.
    xb = 680.0
    bw = max(inp.t_web * k, 24.0)
    n_draw = 1 if general else inp.n_webs
    gap = 28.0
    x_start = xb - (n_draw * bw + (n_draw - 1) * gap) / 2
    for j in range(n_draw):
        xw = x_start + j * (bw + gap)
        s.rect(xw, y0, bw, H, fill=CONCRETE, width=1.4)
        nl = max(inp.n_legs, 2)
        for j2 in range(nl):  # kaki sengkang per web (luar + dalam)
            xl = xw + 5 + (bw - 10) * j2 / (nl - 1)
            s.line(xl, y0 + 6, xl, y0 + H - 6, C_STEEL, 1.6 if j2 in (0, nl - 1)
                   else 1.0)
        if inp.d_duct > 0:
            r = max(inp.d_duct / inp.t_web * bw / 2, 3.0)
            s.circle(xw + bw / 2, y0 + H / 2, r, "white", INK)
        label = f"b_v = {_n(sg.b_v)}" if general else _n(inp.t_web)
        s.dim_h(xw, xw + bw, y0 - 6, label, size=10)
    if general:
        s.text(xb, y0 + H + 22, f"{inp.n_legs} kaki D{_n(inp.d_stirrup)}", size=10,
               color=C_STEEL)
        s.text(xb, y0 - 26, "(b) Potongan melintang", size=11)
    else:
        s.text(xb, y0 + H + 20, f"{inp.n_legs} kaki D{_n(inp.d_stirrup)} per web",
               size=10,
               color=C_STEEL)
        s.text(xb, y0 + H + 36,
               f"b_v = n t_web = {inp.n_webs} × {_n(inp.t_web)} = {_n(ss.b_v)}",
               size=10)
        s.text(xb, y0 - 26, f"(b) Potongan {inp.n_webs} web", size=11)

    if general:
        info = (f"Per web: V_u = {_n(sg.V_u_web, 1)} kN, "
                f"V_p = {_n(sg.V_p_web, 1)} kN, φV_n = {_n(sg.phi_V_n, 1)} kN")
    else:
        info = (f"Seluruh box: V_u* = {_n(ss.V_u_star, 1)} kN, "
                f"φV_n = {_n(ss.phi_V_n, 1)} kN (rangka 45°)")
    s.text(390, y0 + H + 52, info, size=11, color=C_BLUE)
    return s.render()


# ─── GAMBAR 4: TORSI ────────────────────────────────────────────────────────


def fig_torsion(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Sel tertutup (A_o, p_h, b_e), keliling luar (A_cp, p_c), dan A_l."""
    t, rb = res.torsion, res.rebar
    k = min(540.0 / inp.b_top, 260.0 / inp.h)
    x0 = 120 + (540 - inp.b_top * k) / 2
    y0 = 110.0
    s = _Svg(780, y0 + inp.h * k + 160)
    g = _box_outline(s, inp, x0, y0, k)
    yt, yb = y0, y0 + g["H"]

    # Kantilever diarsir (diabaikan untuk A_o)
    tt_mm = inp.t_top
    if g["geo"]["b_cant"] > 1:
        s.poly([(g["x0"], yt), (g["wl"](0.0), yt), (g["wl"](tt_mm), yt + g["tt"]),
                (g["x0"], yt + g["tt"])], fill="url(#hat)", width=1.0)
        s.poly([(g["x0"] + g["W"], yt), (g["wr"](0.0), yt),
                (g["wr"](tt_mm), yt + g["tt"]), (g["x0"] + g["W"], yt + g["tt"])],
               fill="url(#hat)", width=1.0)

    # Garis sumbu sel (A_o, p_h): trapesium
    yc1_mm, yc2_mm = inp.t_top / 2, inp.h - inp.t_bot / 2
    cy1, cy2 = yt + yc1_mm * k, yt + yc2_mm * k
    tl, tr = g["wl"](yc1_mm) + g["tw"] / 2, g["wr"](yc1_mm) - g["tw"] / 2
    bl, br = g["wl"](yc2_mm) + g["tw"] / 2, g["wr"](yc2_mm) - g["tw"] / 2
    s.poly([(tl, cy1), (tr, cy1), (br, cy2), (bl, cy2)], fill=C_BLUE,
           stroke=C_BLUE, width=1.6, dash="7 4", opacity=0.07)
    mx, my = (tl + tr) / 2, (cy1 + cy2) / 2

    def along(xa_, ya_, xb_, yb_, half):
        """Panah sepanjang garis (xa,ya)->(xb,yb) di titik tengahnya."""
        ux, uy = xb_ - xa_, yb_ - ya_
        L = math.hypot(ux, uy)
        ux, uy = ux / L * half, uy / L * half
        xm_, ym_ = (xa_ + xb_) / 2, (ya_ + yb_) / 2
        s.line(xm_ - ux, ym_ - uy, xm_ + ux, ym_ + uy, C_TENDON, 2.2,
               arrow_end=True)

    along(tl, cy1, tr, cy1, 40)
    along(tr, cy1, br, cy2, 25)
    along(br, cy2, bl, cy2, 40)
    along(bl, cy2, tl, cy1, 25)

    def tag(flag: bool) -> str:
        return " (input manual)" if flag else ""

    s.text(mx, my - 10, f"A_o = {t.A_o / 1e6:.4f}×10⁶ mm²{tag(t.A_o_is_override)}",
           size=11, color=C_BLUE)
    s.text(mx, my + 6, f"p_h = {_n(t.p_h)} mm{tag(t.p_h_is_override)}", size=11,
           color=C_BLUE)
    s.text(mx, my + 22, "q = T_u/(2A_o)", size=10, color=C_TENDON)

    # b_e pada web kanan
    s.dim_h(g["xr"] - g["tw"], g["xr"], yb + 12, "", above=False, size=10)
    s.text(g["xr"] + 6, yb + 16, f"b_e = {_n(t.b_e)} mm{tag(t.b_e_is_override)}",
           "start", 10)
    # Keliling luar
    s.text(g["x0"], yt - 56,
           f"Keliling luar: A_cp = {t.A_cp / 1e6:.4f}×10⁶ mm²"
           f"{tag(t.A_cp_is_override)}, "
           f"p_c = {_n(t.p_c)} mm{tag(t.p_c_is_override)}", "start", 11)
    s.text(g["x0"], yt - 38, "Flens kantilever diarsir: diabaikan untuk A_o",
           "start", 10, C_GREY)

    # Pembagian A_l (bila torsi diperhitungkan)
    ly = yb + 62
    if t.required and rb.A_l_top is not None:
        man = " (proporsi manual)" if rb.Al_ratios_manual else ""
        s.text(mx, yt - 8, f"A_ℓ,atas = {_n(rb.A_l_top)} ({rb.ratio_top:.3f})",
               size=10, color=C_STEEL)
        s.text(mx, yb + 34, f"A_ℓ,bawah = {_n(rb.A_l_bot)} ({rb.ratio_bot:.3f})",
               size=10, color=C_STEEL)
        xwl = g["wl"]((yc1_mm + yc2_mm) / 2)
        xwr = g["wr"]((yc1_mm + yc2_mm) / 2)
        s.text(xwl - 6, my - 4, "A_ℓ,web kiri", "end", 10, C_STEEL)
        s.text(xwl - 6, my + 10,
               f"{_n(rb.A_l_web_left)} ({rb.ratio_web_left:.3f})", "end", 10,
               C_STEEL)
        s.text(xwr + 6, my - 4, "A_ℓ,web kanan", "start", 10, C_STEEL)
        s.text(xwr + 6, my + 10,
               f"{_n(rb.A_l_web_right)} ({rb.ratio_web_right:.3f})", "start", 10,
               C_STEEL)
        s.text(60, ly, f"A_ℓ total = {_n(t.A_l)} mm²{man}; nilai dalam mm²"
               " (porsi)", "start", 11, C_STEEL)
    else:
        s.text(60, ly, "Efek torsi boleh diabaikan: A_ℓ tidak diperlukan.", "start", 11,
               C_GREY)

    # Pembagian A_s sisi tarik
    if rb.tension_slab == "top":
        man = " (manual)" if rb.As_ratio_manual else ""
        s.text(60, ly + 20,
               f"A_s pelat atas = {_n(inp.A_s)} mm²: kantilever "
               f"{_n(rb.A_s_cantilever)} ({rb.ratio_cantilever:.3f}){man}, "
               f"dalam sel {_n(rb.A_s_cell)}", "start", 11)
        s.text(60, ly + 38,
               f"Total pelat atas dalam sel (A_s + A_ℓ,atas) = "
               f"{_n(rb.A_s_tension_total)} mm²", "start", 11)
    else:
        txt = f"A_s pelat bawah = {_n(inp.A_s)} mm² (seluruhnya di dalam sel)"
        if rb.A_l_bot is not None:
            txt += f"; total dengan A_ℓ,bawah = {_n(rb.A_s_tension_total)} mm²"
        s.text(60, ly + 20, txt, "start", 11)
    s.text(390, 20,
           f"T_u = {_n(inp.T_u, 1)} kN·m, 0.25φT_cr = {_n(t.T_lim, 1)} kN·m → "
           + ("torsi diperhitungkan" if t.required else "torsi diabaikan"),
           size=12, color=C_BLUE)
    return s.render()


# ─── GAMBAR 5: SKETSA PENULANGAN (RESUME) ───────────────────────────────────

C_WARN = "#d35400"
MAX_BARS_DRAWN = 120  # batas titik per baris agar gambar tetap terbaca


def _even(a: float, b: float, n: int) -> list[float]:
    """n titik merata dari a sampai b (inklusif)."""
    if n <= 0:
        return []
    if n == 1:
        return [(a + b) / 2]
    return [a + (b - a) * j / (n - 1) for j in range(n)]


def fig_rebar(inp: BoxGirderInput, res: BoxGirderOutput) -> str:
    """Sketsa potongan melintang penulangan hasil resume (bukan gambar kerja).

    Posisi pusat batang longitudinal = selimut + d_b sengkang + D/2 dari muka
    beton. A_l didistribusikan pada perimeter luar box (5.7.3.6.3): satu lapis
    di serat terluar pelat atas/bawah (A_l tidak di kantilever) dan di muka luar
    web sepanjang tinggi sengkang tertutup.
    """
    rows = [r for r in res.schedule if r.D and r.status != "tidak perlu"
            and not r.zone.startswith("at_")]
    at_rows = {r.zone: r for r in res.schedule if r.zone.startswith("at_")}
    width = 780.0
    k = min(600.0 / inp.b_top, 300.0 / inp.h)
    x0 = 90 + (600 - inp.b_top * k) / 2
    y0 = 96.0
    s = _Svg(width, y0 + inp.h * k + 152)
    g = _box_outline(s, inp, x0, y0, k)
    geo = g["geo"]
    h = inp.h
    c_mm = inp.cover + inp.d_stirrup  # muka beton ke tepi batang longitudinal

    def X(x_mm: float) -> float:
        return x0 + x_mm * k

    def Y(y_mm: float) -> float:
        return y0 + y_mm * k

    def r_bar(D: float) -> float:
        return 1.2 + D / 16.0

    # Tendon samar sebagai referensi
    if inp.tendons:
        xc = x0 + g["W"] / 2
        for td in inp.tendons:
            if td.x_p is not None:
                s.circle(xc + td.x_p * k, Y(td.y_p), 2.2, "#efc1bb")

    def color(r) -> str:
        return C_WARN if r.status != "OK" else C_STEEL

    def bars(xs_mm: list[float], y_mm: float, r) -> None:
        step = max(1, -(-len(xs_mm) // MAX_BARS_DRAWN))
        rb = r_bar(r.D)
        for x in xs_mm[::step]:
            if getattr(r, "bundle", 1) > 1:  # dua batang disatukan
                s.circle(X(x) - rb * 0.8, Y(y_mm), rb, color(r))
                s.circle(X(x) + rb * 0.8, Y(y_mm), rb, color(r))
            else:
                s.circle(X(x), Y(y_mm), rb, color(r))

    def label(r) -> str:
        if r.zone == "stirrup":
            return (f"Sengkang D{inp.d_stirrup:.0f}–{inp.s:.0f} "
                    f"({inp.n_legs} kaki/web)")
        b = f"{r.bundle}" if getattr(r, "bundle", 1) > 1 else ""
        return f"{r.n} {b}D{r.D:.0f}–{r.spacing:.0f}"

    tt, tb = inp.t_top, inp.t_bot
    xl_top, xr_top = geo["x_left"](0.0), geo["x_right"](0.0)  # muka luar web, atas
    for r in rows:
        D = r.D
        off = c_mm + D / 2
        if r.zone in ("top_cant", "top_cell"):
            y = off if r.face == "outer" else tt - off
            if r.zone == "top_cant":
                n_side = max(r.n // 2, 1)
                xs = _even(off, xl_top, n_side) + _even(xr_top, inp.b_top - off,
                                                        n_side)
                s.line(X(xl_top / 2), Y(y) - 4, X(xl_top / 2), y0 - 14, C_GREY, 0.5)
                s.text(X(xl_top / 2), y0 - 18, f"{label(r)} (2 sisi)", "middle", 9,
                       color(r))
            else:
                xa = geo["x_left"](y) if r.face == "outer" else (
                    geo["x_left"](y) + geo["t_h"])
                xb = geo["x_right"](y) if r.face == "outer" else (
                    geo["x_right"](y) - geo["t_h"])
                xs = _even(xa + off, xb - off, r.n)
                xm = (xa + xb) / 2
                yl = y0 - 30 if r.face == "outer" else Y(tt) + 28
                s.line(X(xm), Y(y), X(xm), yl + (4 if r.face == "outer" else -10),
                       C_GREY, 0.5)
                s.text(X(xm), yl, label(r), "middle", 9, color(r))
            bars(xs, y, r)
        elif r.zone == "bot":
            y = h - off if r.face == "outer" else h - tb + off
            inner = r.face != "outer"
            xa = geo["x_left"](y) + (geo["t_h"] if inner else 0.0)
            xb = geo["x_right"](y) - (geo["t_h"] if inner else 0.0)
            xs = _even(xa + off, xb - off, r.n)
            bars(xs, y, r)
            xm = (xa + xb) / 2
            yl = Y(h) + 22 if r.face == "outer" else Y(h - tb) - 16
            s.line(X(xm), Y(y), X(xm), yl - (10 if r.face == "outer" else -4),
                   C_GREY, 0.5)
            s.text(X(xm), yl, label(r), "middle", 9, color(r))
        elif r.zone in ("web_left", "web_right"):
            left = r.zone == "web_left"
            n_face = max(r.n // max(r.faces, 1), 1)
            # Sepanjang kaki sengkang tertutup; titik sudut sudah ditempati
            # tulangan pelat, sehingga batang web di antara keduanya.
            ys = _even(off, h - off, n_face + 2)[1:-1]
            for y in ys:
                if left:
                    xo = geo["x_left"](y) + off
                    xi = geo["x_left"](y) + geo["t_h"] - off
                else:
                    xo = geo["x_right"](y) - off
                    xi = geo["x_right"](y) - geo["t_h"] + off
                del xi  # muka dalam tanpa A_l (perimeter luar saja)
                s.circle(X(xo), Y(y), r_bar(D), color(r))
            y_mid = (tt + h - tb) / 2
            if left:
                xw = geo["x_left"](y_mid)
                s.line(X(xw), Y(y_mid), X(xw) - 26, Y(y_mid), C_GREY, 0.5)
                s.text(X(xw) - 30, Y(y_mid) + 4, f"{label(r)}", "end", 9, color(r))
                s.text(X(xw) - 30, Y(y_mid) + 17, "per web, muka luar", "end", 8,
                       C_GREY)
            else:
                xw = geo["x_right"](y_mid)
                s.line(X(xw), Y(y_mid), X(xw) + 26, Y(y_mid), C_GREY, 0.5)
                s.text(X(xw) + 30, Y(y_mid) + 4, f"{label(r)}", "start", 9,
                       color(r))
                s.text(X(xw) + 30, Y(y_mid) + 17, "per web, muka luar", "start", 8,
                       C_GREY)

    # Sengkang tertutup per web (selimut dari muka web dan serat terluar)
    cv = inp.cover
    for left in (True, False):
        pts = []
        for y in (cv, h - cv):
            if left:
                xo = geo["x_left"](y) + cv
                xi = geo["x_left"](y) + geo["t_h"] - cv
            else:
                xo = geo["x_right"](y) - cv
                xi = geo["x_right"](y) - geo["t_h"] + cv
            pts.append((xo, y, xi))
        (xo1, y1, xi1), (xo2, y2, xi2) = pts
        s.poly([(X(xo1), Y(y1)), (X(xi1), Y(y1)), (X(xi2), Y(y2)), (X(xo2), Y(y2))],
               fill="none", stroke=C_BLUE, width=1.1)
        # Kaki dalam (hanya geser), merata di antara kaki luar dan dalam web
        n_in = max(inp.n_legs - 2, 0)
        for j in range(1, n_in + 1):
            f = j / (n_in + 1)
            s.line(X(xo1 + (xi1 - xo1) * f), Y(y1), X(xo2 + (xi2 - xo2) * f), Y(y2),
                   C_BLUE, 0.7, dash="3 2")
    # Tulangan transversal torsi A_t di pelat atas/bawah sel (menutup sel)
    for zone, y in (("at_top", cv), ("at_bot", h - cv)):
        r = at_rows.get(zone)
        if r is None:
            continue
        col = C_WARN if r.status != "OK" else C_BLUE
        xa, xb = geo["x_left"](y) + cv, geo["x_right"](y) - cv
        s.line(X(xa), Y(y), X(xb), Y(y), col, 1.8)
        xq = xa + (xb - xa) * 0.25
        yl = y0 - 52 if zone == "at_top" else Y(h) + 42
        s.line(X(xq), Y(y), X(xq), yl + (4 if zone == "at_top" else -10), C_GREY,
               0.5)
        s.text(X(xq), yl,
               f"A_t: D{r.D:.0f}–{r.spacing:.0f} transversal ({r.status})",
               "middle", 9, col)
    st_row = next((r for r in res.schedule if r.zone == "stirrup"), None)
    xm = inp.b_top / 2
    s.text(X(xm), Y(h / 2) - 6, f"Sengkang tertutup D{inp.d_stirrup:.0f}–{inp.s:.0f}",
           "middle", 10, C_BLUE)
    s.text(X(xm), Y(h / 2) + 9, f"{inp.n_legs} kaki per web", "middle", 9, C_BLUE)
    if st_row is not None and st_row.status == "tidak perlu":
        s.text(X(xm), Y(h / 2) + 24, "sengkang perlu (geser + torsi): tidak perlu",
               "middle", 8.5, C_GREY)
    elif st_row is not None and st_row.D:
        s.text(X(xm), Y(h / 2) + 24,
               f"perlu {st_row.A_req:.0f} mm² per kaki, terpasang "
               f"{st_row.A_prov:.0f} mm² ({st_row.status})", "middle",
               8.5, C_WARN if st_row.status != "OK" else C_GREY)

    if not any(r.zone != "stirrup" for r in rows):
        s.text(X(xm), Y(h / 2) + 44,
               "Tidak ada tulangan longitudinal perlu (A_s = 0, A_ℓ torsi tidak "
               "diperlukan)", "middle", 9, C_WARN)

    # Legenda & catatan
    ly = Y(h) + 76
    s.circle(60, ly, 3, C_STEEL)
    s.text(70, ly + 4, "Tulangan longitudinal (resume, n D–spasi)", "start", 10)
    s.line(330, ly, 352, ly, C_BLUE, 1.2)
    s.text(358, ly + 4, "Sengkang / A_t transversal", "start", 10)
    if inp.n_legs > 2:
        s.line(330, ly + 16, 352, ly + 16, C_BLUE, 0.7, dash="3 2")
        s.text(358, ly + 20, "Kaki dalam sengkang (geser)", "start", 10)
    if inp.tendons:
        s.circle(580, ly, 2.4, "#efc1bb")
        s.text(590, ly + 4, "Tendon (referensi)", "start", 10)
    s.text(width / 2, ly + (40 if inp.n_legs > 2 else 24),
           f"Selimut beton c = {_n(inp.cover)} mm ke sengkang; posisi skematis, "
           "bukan gambar kerja.", "middle", 9, C_GREY)
    s.text(width / 2, 22, "Sketsa penulangan (resume tulangan)", "middle", 12,
           C_BLUE)
    return s.render()


def build_figures(inp: BoxGirderInput, res: BoxGirderOutput) -> dict[str, str]:
    """Semua gambar laporan sebagai string SVG."""
    # Mode desain: tampilkan A_s terpasang hasil iterasi
    update = {"A_s": res.flexure.As_used}
    if res.stirrup_design is not None:  # sengkang terpasang (hasil desain)
        update.update({"d_stirrup": res.stirrup_design.D,
                       "s": res.stirrup_design.s,
                       "n_legs": res.stirrup_design.n_legs})
    inp = inp.model_copy(update=update)
    return {
        "section": fig_section(inp, res),
        "flexure": fig_flexure(inp, res),
        "strain": fig_strain(inp, res),
        "shear": fig_shear(inp, res),
        "torsion": fig_torsion(inp, res),
        "rebar": fig_rebar(inp, res),
    }


# ─── GAMBAR NOTASI INPUT (UI, tanpa hasil hitungan) ─────────────────────────

# Label notasi: simbol UI dan nama kolom CSV batch
_NOTATION = {
    "ui": {"b_top": "b_atas", "t_top": "t_atas", "b_bot": "b_bawah",
           "t_bot": "t_bawah", "t_web": "t_web", "h": "h", "b_cant": "b_kant",
           "y_t": "y_t", "S_top": "Sc_top", "S_bot": "Sc_bottom", "A_o": "A_o",
           "p_h": "p_h", "b_e": "b_e", "A_g": "A_g", "I_g": "I_g"},
    "csv": {"b_top": "b_top", "t_top": "hf_top", "b_bot": "b_bottom",
            "t_bot": "hf_bottom", "t_web": "bw/2", "h": "H", "b_cant": "b_kant",
            "y_t": "Ix/Sc_top", "S_top": "Sc_top", "S_bot": "Sc_bottom",
            "A_o": "Ao", "p_h": "Ph", "b_e": "be", "A_g": "A", "I_g": "Ix"},
}


def _notation_shape(geo: dict):
    """Objek ringan untuk box_geometry/_box_outline dari dict input UI."""
    from types import SimpleNamespace

    return SimpleNamespace(
        h=float(geo["h"]), b_top=float(geo["b_top"]), t_top=float(geo["t_top"]),
        b_bot=float(geo["b_bot"]), t_bot=float(geo["t_bot"]),
        t_web=float(geo["t_web"]), b_cant=geo.get("b_cant"),
        tendons=list(geo.get("tendons") or []),
    )


def _notation_frame(geo: dict, width: float, top: float, extra_h: float):
    shape = _notation_shape(geo)
    k = min(480.0 / shape.b_top, 250.0 / shape.h)
    x0 = 150 + (480 - shape.b_top * k) / 2
    s = _Svg(width, top + shape.h * k + extra_h)
    g = _box_outline(s, shape, x0, top, k)
    return s, g, shape, k


def fig_input_geometry(geo: dict, csv_names: bool = False) -> str:
    """Notasi dimensi penampang untuk tab Geometri (UI) atau kolom CSV batch.

    geo: h, b_top, t_top, b_bot, t_bot, t_web, opsional b_cant, d_duct, y_t.
    Nilai (mm) ditulis di samping simbol, kecuali mode CSV (nama kolom saja).
    """
    lab = _NOTATION["csv" if csv_names else "ui"]
    raw = csv_names
    width = 820.0
    s, g, shape, k = _notation_frame(geo, width, 84.0, 110.0)
    y0, H, W = g["y0"], g["H"], g["W"]
    yb = y0 + H
    gm = g["geo"]

    def v(key: str, val: float) -> str:
        return lab[key] if csv_names else f"{lab[key]} = {_n(val)}"

    # Garis sumbu dinding sel (lintasan aliran geser torsi)
    yc1, yc2 = shape.t_top / 2, shape.h - shape.t_bot / 2
    th = gm["t_h"]
    P = g["P"]
    s.poly([P(gm["x_left"](yc1) + th / 2, yc1), P(gm["x_right"](yc1) - th / 2, yc1),
            P(gm["x_right"](yc2) - th / 2, yc2), P(gm["x_left"](yc2) + th / 2, yc2)],
           fill="none", stroke=C_BLUE, width=1.1, dash="6,4")
    xc = g["x0"] + W / 2
    y_lab = y0 + (shape.h - shape.t_bot) * k - 34
    s.text(xc, y_lab, f"{lab['A_o']}: luas di dalam garis putus biru",
           size=10, color=C_BLUE, raw=raw)
    s.text(xc, y_lab + 15, f"{lab['p_h']}: keliling garis tersebut",
           size=10, color=C_BLUE, raw=raw)

    # Sumbu berat
    if geo.get("y_t"):
        yt_mm = float(geo["y_t"])
    else:
        from kft_calc.modules.box_girder.core import _section_props

        yt_mm = _section_props(shape)["yt"]
    ycg = y0 + yt_mm * k
    s.line(g["x0"] - 10, ycg, g["x0"] + W + 10, ycg, C_GREY, 0.9, dash="8,3,2,3")
    s.text(g["x0"] + W - 4, ycg - 5, "sumbu berat", "end", 9, C_GREY)
    s.dim_v(g["x0"] - 26, y0, ycg, v("y_t", yt_mm), "left", 10, C_GREY, raw=raw)

    # Duct di tengah tinggi web
    d_duct = float(geo.get("d_duct") or 0.0)
    y_mid = (shape.t_top + shape.h - shape.t_bot) / 2
    ym = y0 + y_mid * k
    if d_duct > 0:
        r = max(d_duct * k / 2, 2.5)
        for xw in (g["wl"](y_mid) + g["tw"] / 2, g["wr"](y_mid) - g["tw"] / 2):
            s.circle(xw, ym, r, fill="white", stroke=INK)

    # Dimensi utama
    s.dim_h(g["x0"], g["x0"] + W, y0 - 30, v("b_top", shape.b_top), raw=raw)
    s.dim_h(g["xl"], g["xr"], yb + 24, v("b_bot", shape.b_bot), above=False,
            raw=raw)
    s.dim_v(g["x0"] + W + 22, y0, yb, v("h", shape.h), raw=raw)
    s.dim_v(g["x0"] + 12, y0, y0 + g["tt"], "")
    s.text(g["x0"] + 18, y0 + g["tt"] + 14, v("t_top", shape.t_top), "start", 10,
           raw=raw)
    s.dim_v(g["xl"] - 12, yb - g["tb"], yb, v("t_bot", shape.t_bot), "left", 10,
            raw=raw)
    xlw = g["wl"](y_mid)
    s.dim_h(xlw, xlw + g["tw"], ym - 22, "")
    s.text(xlw + g["tw"] + 6, ym - 26, v("t_web", shape.t_web) + " (tebal 1 web)",
           "start", 10, raw=raw)
    s.text(xlw + g["tw"] + 6, ym - 10, f"{lab['b_e']}: tebal dinding efektif torsi",
           "start", 9, C_GREY, raw=raw)
    if shape.b_cant is not None or abs(gm["psi"]) > 1e-9:
        s.dim_h(g["x0"], g["wl"](0.0), y0 - 8, v("b_cant", gm["b_cant"]), size=9,
                raw=raw)

    # Serat atas/bawah: modulus penampang dari model
    s.text(g["x0"] + W, y0 - 6, f"serat atas: {lab['S_top']}", "end", 10, raw=raw)
    s.text(g["xr"] + 6, yb + 4, f"serat bawah: {lab['S_bot']}", "start", 10,
           raw=raw)

    ly = yb + 62
    props = ", ".join(lab[x] for x in ("A_g", "I_g", "S_top", "S_bot", "A_o", "p_h",
                                       "b_e"))
    s.text(40, ly, f"Satuan mm. {props}: properti penampang dari model, menimpa "
           "hitungan geometri.", "start", 10, raw=raw)
    if d_duct > 0:
        s.circle(46, ly + 20, 4, "white", INK)
        s.text(56, ly + 24, f"duct di web, diameter {_n(d_duct)} mm", "start", 10)
    title = ("Nama kolom CSV design properties" if csv_names
             else "Notasi dimensi penampang (nilai input saat ini, mm)")
    s.text(width / 2, 18, title, size=12, color=C_BLUE)
    return s.render()


def fig_input_tendon(geo: dict, tendons: list) -> str:
    """Asal ukur tendon: y_p dari serat atas, x_p dari centerline box (kiri negatif)."""
    width = 820.0
    s, g, shape, k = _notation_frame({**geo, "tendons": tendons}, width, 80.0, 130.0)
    y0, H, W = g["y0"], g["H"], g["W"]
    xc = g["x0"] + W / 2

    if tendons:
        _draw_tendons(s, shape, g, y0, k)

    # Sumbu acuan: serat atas (x_p) dan centerline (y_p)
    s.line(g["x0"] - 12, y0, g["x0"] + W + 12, y0, C_BLUE, 1.2, dash="6,3")
    s.line(xc, y0 - 22, xc, y0 + H + 12, C_BLUE, 1.2, dash="6,3")
    s.circle(xc, y0, 4.5, C_BLUE)
    s.text(xc + 6, y0 - 8, "(0, 0)", "start", 10, C_BLUE)
    s.text(g["x0"] + W + 16, y0 + 4, "serat atas", "start", 10, C_BLUE)
    s.text(xc, y0 + H + 26, "centerline box", size=10, color=C_BLUE)
    s.line(xc + 40, y0 - 34, xc + 90, y0 - 34, C_BLUE, 1.0, arrow_end=True)
    s.text(xc + 94, y0 - 30, "x_p + (kanan)", "start", 10, C_BLUE)
    s.line(xc - 40, y0 - 34, xc - 90, y0 - 34, C_BLUE, 1.0, arrow_end=True)
    s.text(xc - 94, y0 - 30, "x_p − (kiri)", "end", 10, C_BLUE)
    s.line(xc + 14, y0 + 20, xc + 14, y0 + 60, C_BLUE, 1.0, arrow_end=True)
    s.text(xc + 18, y0 + 46, "y_p +", "start", 10, C_BLUE)

    # Contoh: tendon pertama dengan x_p diberi garis ukur y_p dan x_p
    ex = next((t for t in tendons if t.x_p is not None), None)
    if ex is not None:
        xt, yt = xc + ex.x_p * g["kx"], y0 + ex.y_p * k
        s.add(f"<circle cx='{xt:.1f}' cy='{yt:.1f}' r='7' fill='none' "
              f"stroke='{C_TENDON}' stroke-width='1.5'/>")
        right = ex.x_p > 0
        # y_p: garis ukur di luar penampang + garis bantu dari tendon
        xd = g["x0"] + W + 30 if right else g["x0"] - 30
        s.line(xt, yt, xd, yt, C_TENDON, 0.7, dash="3,3")
        s.dim_v(xd, y0, yt, f"y_p = {_n(ex.y_p)}", "right" if right else "left",
                10, C_TENDON)
        # x_p: garis ukur di bawah penampang + garis bantu dari tendon
        ydim = y0 + H + 44
        s.line(xt, yt, xt, ydim, C_TENDON, 0.7, dash="3,3")
        s.dim_h(min(xc, xt), max(xc, xt), ydim, f"x_p = {_n(ex.x_p)}",
                above=False, size=10, color=C_TENDON)
        note = f"Contoh berlingkar: tendon {ex.id}."
    elif tendons:
        note = "Tendon tanpa x_p digambar skematis di dekat web."
    else:
        note = "Belum ada tendon: penampang dihitung sebagai beton bertulang."

    ly = y0 + H + 80
    s.circle(46, ly, 3.5, C_TENDON)
    s.text(56, ly + 4, f"Tendon dari tabel ({len(tendons)}). {note}", "start", 10,
           raw=True)
    s.text(40, ly + 24, "y_p diukur dari serat atas ke titik berat tendon (positif ke "
           "bawah); x_p dari centerline box (kiri negatif). Satuan mm.", "start", 10)
    s.text(40, ly + 42, "x_p hanya untuk gambar, tidak memengaruhi kapasitas.",
           "start", 10, C_GREY)
    s.text(width / 2, 18, "Asal pengukuran posisi tendon", size=12, color=C_BLUE)
    return s.render()
