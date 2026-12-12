"""
Aplikasi NiceGUI punching shear pilecap.

Menjalankan:
    kft-calc ui punching-shear                                   # jendela desktop
    uv run python -m kft_calc.modules.punching_shear.ui --browser # tab browser

Perhitungan ada di core.py; file input `.json` memakai key `in_*` yang sama
dengan UI Streamlit lama. Tidak ada kalkulasi rekayasa di sini.
"""

from __future__ import annotations

from pathlib import Path

from nicegui import ui

from kft_calc import OutputFormat
from kft_calc.modules.punching_shear.cli import _build_report_context
from kft_calc.modules.punching_shear.core import (
    PilePosition,
    PunchingShearInput,
    calculate_punching_shear,
)
from kft_calc.modules.punching_shear.figures import fig_input_punching
from kft_calc.modules.punching_shear.ui_help import HELP
from kft_calc.shared import nicegui_calc as calc
from kft_calc.shared import nicegui_kit as kit

MODULE_NAME = "punching_shear"
REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"
ENUM_KEYS = {"in_position": PilePosition, "in_output_format": OutputFormat}
DEFAULT_PORT = 8504
POSITIONS = {
    PilePosition.CORNER: "Corner (tiang ujung)",
    PilePosition.EDGE: "Edge (tiang tepi)",
    PilePosition.INNER: "Inner (tiang dalam)",
}


def default_state() -> dict:
    return {
        "in_P_u": 12100.0, "in_fc": 35.0, "in_D": 1800.0, "in_t": 3000.0,
        "in_cover": 50.0, "in_a_1": 2597.6, "in_a_2": 2597.6,
        "in_position": PilePosition.CORNER, "in_use_bo_override": False,
        "in_bo_override": 10000.0, "in_element_id": "PILECAP-01",
        **calc.REPORT_DEFAULTS,
    }


def build_input(S: dict) -> PunchingShearInput:
    return PunchingShearInput(
        P_u=S["in_P_u"], fc=S["in_fc"], D=S["in_D"], t=S["in_t"],
        cover=S["in_cover"], a_1=S["in_a_1"], a_2=S["in_a_2"],
        pile_position=PilePosition(S["in_position"]),
        b_o_override=S["in_bo_override"] if S["in_use_bo_override"] else None)


def _inputs(S: dict) -> None:
    kit.section("Beban")
    kit.num(S, "in_P_u", "P_u - beban aksial terfaktor (kN)", 100.0, None,
            HELP["P_u"], 1.0, 100000.0)
    kit.section("Material")
    kit.num(S, "in_fc", "f'c - kuat tekan beton (MPa)", 5.0, None, HELP["fc"],
            1.0, 100.0)
    kit.section("Geometri tiang dan pilecap (mm)")
    with ui.grid(columns=2).classes("w-full gap-2"):
        kit.num(S, "in_D", "D - diameter tiang", 100.0, None, HELP["D"], 100.0,
                5000.0)
        kit.num(S, "in_t", "t - tebal pilecap", 100.0, None, HELP["t"], 100.0,
                10000.0)
        kit.num(S, "in_cover", "Cover - selimut beton", 5.0, None, HELP["cover"],
                10.0, 200.0)
    kit.section("Posisi tiang")
    kit.select(S, "in_position", POSITIONS, "Posisi tiang", HELP["position"])
    with ui.grid(columns=2).classes("w-full gap-2"):
        kit.num(S, "in_a_1", "a_1 - jarak ke tepi arah 1", 50.0, None, HELP["a_1"],
                1.0, 10000.0).bind_visibility_from(
            S, "in_position", backward=lambda v: v != PilePosition.INNER)
        kit.num(S, "in_a_2", "a_2 - jarak ke tepi arah 2", 50.0, None, HELP["a_2"],
                1.0, 10000.0).bind_visibility_from(
            S, "in_position", backward=lambda v: v == PilePosition.CORNER)
    kit.section("b_o override (opsional)")
    chk = kit.check(S, "in_use_bo_override", "Override b_o secara manual",
                    HELP["use_bo_override"])
    kit.num(S, "in_bo_override", "b_o manual (mm)", 100.0, None,
            HELP["bo_override"], 1.0, 100000.0).bind_visibility_from(chk, "value")


def _compute(S: dict):
    inp = build_input(S)
    return inp, calculate_punching_shear(inp)


def _show(inp, r) -> None:
    ok = r.status == "OK"
    with ui.row().classes("w-full gap-3 no-wrap"):
        kit.metric("V_r", f"{r.V_r:,.1f} kN", ok)
        kit.metric("P_u", f"{inp.P_u:,.1f} kN")
        kit.metric("Utilization P_u / V_r", f"{r.utilization_ratio:.4f}", ok)
        kit.metric("Status", "OK" if ok else "NOT OK", ok)
    with ui.row().classes("w-full gap-4 no-wrap items-start"):
        with ui.card().classes("kc-card grow basis-0"):
            calc.kv_table("Properti geometri", [
                ("A", f"{r.A:,.0f} mm²", "Luas tiang"),
                ("c_1", f"{r.c_1:.1f} mm", "Persegi ekuivalen"),
                ("c_2", f"{r.c_2:.1f} mm", "Persegi ekuivalen"),
                ("d_v", f"{r.d_v:.1f} mm", "t - cover"),
                ("a_1", f"{r.a_1:.1f} mm", "Jarak ke tepi arah 1"),
                ("a_2", f"{r.a_2:.1f} mm", "Jarak ke tepi arah 2"),
                ("b_o", f"{r.b_o:,.1f} mm",
                 "Override manual" if r.b_o_is_override else "Penampang kritis"),
            ])
        with ui.card().classes("kc-card grow basis-0"):
            calc.kv_table("Kapasitas geser", [
                ("beta_c", f"{r.beta_c:.4f}", "max(c1,c2)/min(c1,c2)"),
                ("phi_V", f"{r.phi_V}", "AASHTO"),
                ("V_n1", f"{r.V_n1:,.1f} kN", "Eq. 5.12.8.6.3-1"),
                ("V_n_max", f"{r.V_n_max:,.1f} kN", "Eq. 5.12.8.6.3-1"),
                ("V_n", f"{r.V_n:,.1f} kN", "min(V_n1, V_n_max)"),
                ("V_r", f"{r.V_r:,.1f} kN", "phi_V * V_n"),
            ], third="Referensi")
    if ok:
        calc.status_banner(True, f"V_r = {r.V_r:,.1f} kN ≥ P_u = {inp.P_u:,.1f} kN "
                           "- kapasitas memenuhi syarat.")
    else:
        calc.status_banner(False, f"V_r = {r.V_r:,.1f} kN < P_u = {inp.P_u:,.1f} kN "
                           "- kapasitas TIDAK memenuhi syarat.")


MODULE = calc.CalcModule(
    module=MODULE_NAME,
    title="Punching Shear Pilecap",
    subtitle="Geser pons tiang pada pilecap · AASHTO LRFD 2020",
    help=HELP,
    template=REPORT_TEMPLATE,
    default_state=default_state,
    enum_keys=ENUM_KEYS,
    inputs=_inputs,
    preview=lambda S: fig_input_punching(S["in_D"], S["in_t"], S["in_cover"],
                                         S["in_a_1"], S["in_a_2"],
                                         S["in_position"]),
    preview_title="Ilustrasi notasi (denah tiang dan potongan pilecap)",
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
    """Entry point skrip `punching-shear-ui` (sama dengan
    `kft-calc ui punching-shear`)."""
    main()


if __name__ in {"__main__", "__mp_main__"}:
    main()
