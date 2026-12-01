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
