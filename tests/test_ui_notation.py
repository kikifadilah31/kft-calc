"""
Gambar notasi input dan help UI untuk modul punching shear dan confinement.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


def _text(svg: str) -> str:
    ET.fromstring(svg)  # SVG valid
    assert '"' not in svg  # aman untuk streamlit/Typst
    return re.sub(r"<[^>]+>", "", svg)


@pytest.mark.parametrize("position, present, absent", [
    ("corner", ["a1 = 2598", "a2 = 2598"], []),
    ("edge", ["a1 = 2598"], ["a2 = 2598"]),
    ("inner", [], ["a1 = 2598", "a2 = 2598"]),
])
def test_punching_figure_per_position(position, present, absent):
    from kft_calc.modules.punching_shear.core import (
        PunchingShearInput,
        calculate_punching_shear,
    )
    from kft_calc.modules.punching_shear.figures import fig_input_punching

    txt = _text(fig_input_punching(1800.0, 3000.0, 50.0, 2597.6, 2597.6, position))
    for word in ["D = 1800", "c1 = 1595", "dv/2", "t = 3000", "dv = 2950",
                 "cover = 50", *present]:
        assert word in txt
    for word in absent:
        assert word not in txt
    # b_o di gambar sama dengan hasil perhitungan
    res = calculate_punching_shear(PunchingShearInput(
        P_u=12100.0, fc=35.0, D=1800.0, t=3000.0, cover=50.0, a_1=2597.6,
        a_2=2597.6, pile_position=position))
    assert f"bo = {res.b_o:.0f} mm" in txt


def test_confinement_figure():
    from kft_calc.modules.confinement.figures import fig_input_confinement

    txt = _text(fig_input_confinement(1500.0, 50.0, 22.0))
    for word in ("D = 1500", "dc = 1400", "cover = 50", "dsp = 22", "s = spasi"):
        assert word in txt


@pytest.mark.parametrize("module, toggle", [
    ("punching_shear", "Override b_o secara manual"),
    ("confinement", None),
])
def test_every_input_has_help(module, toggle):
    import importlib

    from streamlit.testing.v1 import AppTest

    ui = importlib.import_module(f"kft_calc.modules.{module}.ui")
    at = AppTest.from_file(str(Path(ui.__file__)), default_timeout=60)
    at.run()
    if toggle:
        next(c for c in at.checkbox if c.label == toggle).check().run()
    assert not at.exception
    widgets = [*at.number_input, *at.selectbox, *at.radio, *at.checkbox,
               *at.text_input]
    assert widgets
    missing = [w.label for w in widgets if not (w.help or "").strip()]
    assert not missing, f"Input tanpa help: {missing}"
    # gambar notasi dirender tanpa peringatan gagal
    assert not any("Gambar notasi" in w.value for w in at.warning)


HEADER = {"client": "C", "project": "P", "project_number": "1", "job": "1",
          "date": "01/12/2026", "version": "V1", "engineer": "E",
          "checked_by": "AD", "reviewer": "R"}


@pytest.mark.parametrize("module", ["punching_shear", "confinement"])
def test_report_contains_notation_figure(module):
    import importlib

    from kft_calc import OutputFormat
    from kft_calc.shared.renderer import render_report

    cli = importlib.import_module(f"kft_calc.modules.{module}.cli")
    core = importlib.import_module(f"kft_calc.modules.{module}.core")
    if module == "punching_shear":
        inp = core.PunchingShearInput(P_u=12100.0, fc=35.0, D=1800.0, t=3000.0,
                                      cover=50.0, a_1=2597.6, a_2=2597.6)
        res = core.calculate_punching_shear(inp)
    else:
        inp = core.ConfinementInput(fc=30.0, fyh=420.0, D=1500.0, cover=50.0,
                                    d_sp=22.0)
        res = core.calculate_metrics(inp)
    ctx = cli._build_report_context(inp, res, dict(HEADER))
    typ = render_report(cli.REPORT_TEMPLATE, dict(ctx), OutputFormat.TYP).decode()
    assert 'image(bytes("<svg' in typ and "Notasi" in typ
    pdf = render_report(cli.REPORT_TEMPLATE, ctx, OutputFormat.PDF)
    assert pdf[:4] == b"%PDF"


def test_box_girder_report_has_tendon_origin():
    from kft_calc import OutputFormat
    from kft_calc.modules.box_girder.context import build_report_context
    from kft_calc.modules.box_girder.core import (
        BoxGirderInput,
        MomentSign,
        TendonLayer,
        calculate_box_girder,
    )
    from kft_calc.modules.box_girder.ui_logic import REPORT_TEMPLATE
    from kft_calc.shared.renderer import render_report

    inp = BoxGirderInput(
        fc=50.0, fpe=1100.0, fy=420.0, d_duct=100.0, s=150.0, d_stirrup=19.0,
        h=3000.0, b_top=11200.0, t_top=400.0, b_bot=6300.0, t_bot=400.0,
        t_web=600.0, d_s=2900.0, A_s=20000.0, M_u=50000.0, V_u=0.0,
        moment_sign=MomentSign.NEGATIVE,
        tendons=[TendonLayer(id="T1", A_ps=3080.0, y_p=250.0, x_p=-2500.0)])
    res = calculate_box_girder(inp)
    ctx = build_report_context(inp, res, dict(HEADER, station="1", elem="1",
                                               part="I"), "T")
    typ = render_report(REPORT_TEMPLATE, ctx, OutputFormat.TYP).decode()
    assert "Asal pengukuran posisi tendon" in typ
