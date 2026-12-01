"""
Penyusun context Jinja2 untuk laporan box girder.

Dipakai bersama oleh cli.py dan ui.py. Tidak ada kalkulasi rekayasa di sini;
hanya penggabungan input, output, dan informasi header.
"""

from kft_calc.modules.box_girder.core import BoxGirderInput, BoxGirderOutput
from kft_calc.modules.box_girder.figures import build_figures

HEADER_KEYS = (
    "client",
    "project",
    "project_number",
    "job",
    "date",
    "version",
    "engineer",
    "checked_by",
    "reviewer",
    "station",
    "elem",
    "part",
)


def build_report_context(
    inputs: BoxGirderInput,
    result: BoxGirderOutput,
    header_info: dict,
    element_id: str,
) -> dict:
    """Gabungkan input (`i`), output (`r`), gambar SVG (`figs`), dan header."""
    ctx = {key: header_info.get(key, "") for key in HEADER_KEYS}
    ctx["element_id"] = element_id
    ctx["i"] = inputs.model_dump(mode="json")
    ctx["i"]["A_s"] = result.flexure.As_used  # Mode desain: A_s terpasang
    if result.stirrup_design is not None:  # Mode spasi/diameter: sengkang hasil
        ctx["i"]["d_stirrup"] = result.stirrup_design.D
        ctx["i"]["s"] = result.stirrup_design.s
        ctx["i"]["n_legs_min"] = inputs.n_legs  # minimum input user
        ctx["i"]["n_legs"] = result.stirrup_design.n_legs
    ctx["r"] = result.model_dump(mode="json")
    ctx["figs"] = build_figures(inputs, result)
    return ctx
