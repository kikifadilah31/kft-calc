"""
Pembangun SVG sederhana bersama untuk gambar laporan dan ilustrasi UI.

Aturan string SVG: atribut memakai kutip tunggal, tanpa kutip ganda, garis
miring terbalik, atau baris baru, agar aman disisipkan ke string Typst
`image(bytes("..."), format: "svg")`.
"""

import re
from xml.sax.saxutils import escape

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
