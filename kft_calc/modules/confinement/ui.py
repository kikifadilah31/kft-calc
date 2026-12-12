"""
Aplikasi NiceGUI confinement pier bundar.

Menjalankan:
    kft-calc ui confinement                                   # jendela desktop
    uv run python -m kft_calc.modules.confinement.ui --browser # tab browser

Perhitungan ada di core.py; file input `.json` memakai key `in_*` yang sama
dengan UI Streamlit lama. Tidak ada kalkulasi rekayasa di sini.
"""

from __future__ import annotations

from pathlib import Path

from nicegui import ui

from kft_calc import OutputFormat
from kft_calc.modules.confinement.cli import _build_report_context
from kft_calc.modules.confinement.core import ConfinementInput, calculate_metrics
from kft_calc.modules.confinement.figures import fig_input_confinement
from kft_calc.modules.confinement.ui_help import HELP
from kft_calc.shared import nicegui_calc as calc
from kft_calc.shared import nicegui_kit as kit

MODULE_NAME = "confinement"
REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"
ENUM_KEYS = {"in_output_format": OutputFormat}
DEFAULT_PORT = 8503


def default_state() -> dict:
    return {
        "in_fc": 30.0, "in_fyh": 420.0, "in_D": 1500.0, "in_cover": 50.0,
        "in_d_sp": 22.0, "in_element_id": "PIER-01", **calc.REPORT_DEFAULTS,
    }


def build_input(S: dict) -> ConfinementInput:
    return ConfinementInput(fc=S["in_fc"], fyh=S["in_fyh"], D=S["in_D"],
                            cover=S["in_cover"], d_sp=S["in_d_sp"])


def _inputs(S: dict) -> None:
    kit.section("Material")
    kit.num(S, "in_fc", "f'c - kuat tekan beton (MPa)", 5.0, None, HELP["fc"],
            1.0, 100.0)
    kit.num(S, "in_fyh", "f_yh - leleh tulangan transversal (MPa)", 10.0, None,
            HELP["fyh"], 1.0, 1000.0)
    kit.section("Geometri")
    kit.num(S, "in_D", "D - diameter kolom (mm)", 100.0, None, HELP["D"], 100.0,
            10000.0)
    kit.num(S, "in_cover", "Cover - selimut beton (mm)", 5.0, None, HELP["cover"],
            10.0, 199.0)
    kit.num(S, "in_d_sp", "d_sp - diameter spiral (mm)", 1.0, None, HELP["d_sp"],
            1.0, 50.0)


def _compute(S: dict):
    inp = build_input(S)
    return inp, calculate_metrics(inp)


def _show(inp, r) -> None:
    ok = r.status == "OK"
    with ui.row().classes("w-full gap-3 no-wrap"):
        kit.metric("ρs,req (menentukan)", f"{r.rho_s_req:.5f}", None,
                   r.governing_eq)
        kit.metric("s_design", f"{r.s_design:.1f} mm", ok)
        kit.metric("s_max", f"{r.s_max:.1f} mm")
        kit.metric("Status", "OK" if ok else "NOT OK", ok)
    with ui.row().classes("w-full gap-4 no-wrap items-start"):
        with ui.column().classes("grow basis-0 gap-4"):
            with ui.card().classes("kc-card w-full"):
                calc.kv_table("Properti penampang", [
                    ("dc", f"{r.dc:.1f} mm", "Diameter inti kolom"),
                    ("Ag", f"{r.Ag:,.0f} mm²", "Luas penampang kotor"),
                    ("Ac", f"{r.Ac:,.0f} mm²", "Luas inti kolom"),
                ])
            with ui.card().classes("kc-card w-full"):
                calc.kv_table("Rasio volumetrik", [
                    ("ρs1", f"{r.rho_s1:.5f}", "AASHTO Eq. 5.11.4.1.4-1"),
                    ("ρs2", f"{r.rho_s2:.5f}", "AASHTO Eq. 5.6.4.6-1"),
                    ("ρs,req", f"{r.rho_s_req:.5f}", f"max → {r.governing_eq}"),
                ], third="Referensi")
        with ui.card().classes("kc-card grow basis-0"):
            calc.kv_table("Spasi tulangan", [
                ("s_max1", f"{r.s_max1:.1f} mm", "D/4"),
                ("s_max2", f"{r.s_max2:.1f} mm", "100 mm (≈4 in)"),
                ("s_max", f"{r.s_max:.1f} mm", "min(s_max1, s_max2)"),
                ("Asp", f"{r.Asp:.1f} mm²", "Luas penampang spiral"),
                ("s_req", f"{r.s_req:.1f} mm", "4·Asp / (dc·ρs,req)"),
                ("s_design", f"{r.s_design:.1f} mm", "min(s_req, s_max)"),
            ])
    if ok:
        calc.status_banner(True, f"s_design = {r.s_design:.1f} mm ≥ 25 mm - spasi "
                           "memenuhi syarat kemudahan pelaksanaan.")
    else:
        calc.status_banner(False, f"s_design = {r.s_design:.1f} mm < 25 mm - spasi "
                           "terlalu rapat, berisiko keropos (honeycomb).")


MODULE = calc.CalcModule(
    module=MODULE_NAME,
    title="Confinement Pier Bundar",
    subtitle="Tulangan spiral kolom bundar · AASHTO LRFD 2020",
    help=HELP,
    template=REPORT_TEMPLATE,
    default_state=default_state,
    enum_keys=ENUM_KEYS,
    inputs=_inputs,
    preview=lambda S: fig_input_confinement(S["in_D"], S["in_cover"], S["in_d_sp"]),
    preview_title="Ilustrasi notasi (penampang dan spiral)",
    compute=_compute,
    show=_show,
    report_context=_build_report_context,
    port=DEFAULT_PORT,
)


def build_app() -> None:
    calc.build_page(MODULE)


def main(argv: list[str] | None = None) -> None:
    calc.main(MODULE, argv)


def run_ui() -> None:
    """Entry point skrip `confinement-ui` (sama dengan `kft-calc ui confinement`)."""
    main()


if __name__ in {"__main__", "__mp_main__"}:
    main()
