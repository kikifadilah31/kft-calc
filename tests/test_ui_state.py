"""
Simpan dan muat input UI (kft_calc/shared/ui_state.py) untuk semua modul.
"""

import json
from enum import Enum
from pathlib import Path

import pytest

from kft_calc.shared.ui_state import apply_inputs, dump_inputs, file_stem, load_inputs


class Color(str, Enum):
    RED = "red"
    BLUE = "blue"


def test_round_trip_types():
    state = {"in_fc": 50.0, "in_n": 2, "in_on": True, "in_name": "Proyek A",
             "in_color": Color.BLUE, "page": "batch", "tendon_df": object()}
    raw = dump_inputs(state, "mod", {"tendons": [{"ID": "T1", "A_ps": 3080.0}]})
    data = json.loads(raw)
    assert data["module"] == "mod" and "page" not in data["inputs"]
    assert data["inputs"]["in_color"] == "blue"
    values, extra, notes = load_inputs(raw, "mod", {"in_color": Color})
    assert values == {"in_fc": 50.0, "in_n": 2, "in_on": True,
                      "in_name": "Proyek A", "in_color": Color.BLUE}
    assert isinstance(values["in_fc"], float) and values["in_color"] is Color.BLUE
    assert extra == {"tendons": [{"ID": "T1", "A_ps": 3080.0}]} and not notes


def test_reject_other_module_and_bad_file():
    raw = dump_inputs({"in_fc": 30.0}, "confinement")
    with pytest.raises(ValueError, match="confinement"):
        load_inputs(raw, "punching_shear")
    with pytest.raises(ValueError, match="bukan file input"):
        load_inputs(b'{"a": 1}', "confinement")
    with pytest.raises(ValueError, match="JSON"):
        load_inputs(b"not json", "confinement")


def test_unknown_values_and_coercion():
    raw = json.dumps({"kft_calc_input": 1, "module": "m", "inputs": {
        "in_color": "green", "other": 1, "in_fc": 50}}).encode()
    values, _, notes = load_inputs(raw, "m", {"in_color": Color})
    assert values == {"in_fc": 50}
    assert any("in_color" in n for n in notes) and any("other" in n for n in notes)
    state = {"in_fc": 30.0}
    assert apply_inputs(state, values) == []
    assert state["in_fc"] == 50.0 and isinstance(state["in_fc"], float)
    # input yang tidak ada di file tetap memakai nilai bawaan
    assert apply_inputs(state, {}) == [] and state == {"in_fc": 50.0}


def test_file_stem():
    assert file_stem("box_girder", "Proyek A/B", "STA 71") == \
        "box_girder_Proyek-A-B_STA-71"
    assert file_stem("", "") == "input"


# ── Simpan -> muat di aplikasi ──────────────────────────────────────────────

def _widget_state(at) -> dict:
    ws = [*at.number_input, *at.selectbox, *at.radio, *at.checkbox,
          *at.text_input, *at.text_area]
    return {w.key: w.value for w in ws if w.key and w.key.startswith("in_")}


def _metrics(at) -> list:
    return [(m.label, m.value) for m in at.metric]


CHANGES = {
    "punching_shear": {"in_P_u": 15000.0, "in_t": 2800.0, "in_use_bo_override": True,
                       "in_project": "Revisi", "in_position": "edge"},
    "confinement": {"in_fc": 35.0, "in_D": 1800.0, "in_d_sp": 19.0,
                    "in_element_id": "PIER-02"},
    "box_girder": {"in_M_u": 700000.0, "in_ovr_y_t": True, "in_ovr_Sc": False,
                   "in_bar_mode": "check", "in_moment_sign": "positive",
                   "in_station": "72"},
}


@pytest.mark.parametrize("module", ["punching_shear", "confinement", "box_girder"])
def test_save_then_load_restores_ui(module):
    import importlib

    from streamlit.testing.v1 import AppTest

    ui = importlib.import_module(f"kft_calc.modules.{module}.ui")
    enum_keys = ui.ENUM_KEYS

    def fresh():
        at = AppTest.from_file(str(Path(ui.__file__)), default_timeout=120)
        at.run()
        return at

    # 1. ubah sebagian input (lewat file buatan sendiri agar enum ikut dites)
    at1 = fresh()
    base = _widget_state(at1)
    raw0 = json.dumps({"kft_calc_input": 1, "module": module,
                       "inputs": {**base, **CHANGES[module]}}, default=str)
    vals, _, notes = load_inputs(raw0, module, enum_keys)
    assert not notes
    for k, v in vals.items():
        at1.session_state[k] = v
    extra = None
    if module == "box_girder":
        df = at1.session_state["tendon_df"].iloc[:10].copy()
        df.loc[0, "y_p"] = 300.0
        at1.session_state["tendon_df"] = df
        at1.session_state["tendon_ver"] = 1
        extra = {"tendons": df.to_dict("records")}
    at1.run()
    assert not at1.exception
    saved = _widget_state(at1)
    for k in CHANGES[module]:
        assert k in saved

    # 2. simpan, lalu muat di sesi baru
    raw = dump_inputs(saved, module, extra)
    vals, ext, notes = load_inputs(raw, module, enum_keys)
    assert not notes
    at2 = AppTest.from_file(str(Path(ui.__file__)), default_timeout=120)
    for k, v in vals.items():
        at2.session_state[k] = v
    if module == "box_girder":
        import pandas as pd

        at2.session_state["tendon_df"] = pd.DataFrame(ext["tendons"])
        at2.session_state["tendon_ver"] = 1
    at2.run()
    assert not at2.exception
    assert not [w.value for w in at2.warning if "Session State" in w.value]
    assert _widget_state(at2) == saved

    # 3. hasil hitungan sama
    for at in (at1, at2):
        next(b for b in at.button if "Hitung" in b.label).click().run()
        assert not at.exception
    assert _metrics(at1) == _metrics(at2) and _metrics(at1)
