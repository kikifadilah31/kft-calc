"""
Simpan dan muat input UI (kft_calc/shared/ui_state.py) untuk semua modul.
"""

import json
from enum import Enum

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
