"""
UI NiceGUI punching shear dan confinement (kerangka kft_calc/shared/nicegui_calc).

Diuji dengan simulasi pengguna NiceGUI (tanpa browser): help tiap isian,
hitung, simpan -> muat -> hasil sama, laporan PDF.
"""

import asyncio
import importlib
import json

import pytest
from nicegui import ui
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.testing.user_simulation import user_simulation

from kft_calc.shared.ui_state import dump_inputs, load_inputs

MODULES = ["punching_shear", "confinement"]

CHANGES = {
    "punching_shear": {"in_P_u": 15000.0, "in_t": 2800.0, "in_use_bo_override": True,
                       "in_project": "Revisi", "in_position": "edge"},
    "confinement": {"in_fc": 35.0, "in_D": 1800.0, "in_d_sp": 19.0,
                    "in_element_id": "PIER-02"},
}
RESULT_TITLE = {"punching_shear": "Kapasitas geser",
                "confinement": "Spasi tulangan"}


def _ui(module):
    return importlib.import_module(f"kft_calc.modules.{module}.ui")


def _sim(module, flow):
    async def main():
        async with user_simulation(root=_ui(module).build_app) as user:
            await user.open("/")
            await flow(user)
    asyncio.run(main())


def _click(user, label: str) -> None:
    user.find(kind=ui.button, content=label).click()


def _missing_help(user) -> list[str]:
    els = list(user.client.elements.values())
    targets = {e.props.get("target") for e in els if isinstance(e, ui.tooltip)}
    kinds = (ui.number, ui.select, ui.checkbox, ui.input, ui.upload)
    return [e.props.get("label") or type(e).__name__ for e in els
            if isinstance(e, kinds)
            and not {f"#{e.html_id}", f'[for="{e.html_id}"]'} & targets]


def _metrics(user) -> list[str]:
    return sorted(e.text for e in user.find(kind=ui.label).elements
                  if "val" in e.classes)


@pytest.mark.parametrize("module", MODULES)
def test_logic_defaults_compute(module):
    m = _ui(module)
    S = m.default_state()
    inp, res = m.MODULE.compute(S)
    assert res.status in ("OK", "NOT OK")
    # .json lama (UI Streamlit, key in_*) tetap terbaca
    vals, _, notes = load_inputs(dump_inputs(S, m.MODULE_NAME), m.MODULE_NAME,
                                 m.ENUM_KEYS)
    assert not notes and vals == S


@pytest.mark.parametrize("module", MODULES)
def test_every_input_has_help(module):
    async def flow(user):
        await user.should_see("Ilustrasi notasi")
        if module == "punching_shear":
            user.find(kind=ui.checkbox,
                      content="Override b_o secara manual").elements.pop().value = True
        assert not _missing_help(user), _missing_help(user)
        await user.should_see(kind=ui.html)
        assert not any("belum bisa dibuat" in (e.content or "")
                       for e in user.find(kind=ui.html).elements)
    _sim(module, flow)


@pytest.mark.parametrize("module", MODULES)
def test_save_load_compute_report(module):
    m = _ui(module)

    async def flow(user):
        _click(user, "Hitung")
        await user.should_see(RESULT_TITLE[module])
        base_metrics = _metrics(user)

        # simpan file, ubah sebagian input di file, muat lagi
        _click(user, "Simpan")
        data = json.loads((await user.download.next(timeout=10)).content)
        assert data["module"] == m.MODULE_NAME
        assert set(data["inputs"]) == set(m.default_state())
        data["inputs"].update(CHANGES[module])
        up = user.find(marker="open-json").elements.pop()
        await up.handle_uploads([SmallFileUpload(
            "in.json", "application/json", json.dumps(data).encode())])
        await user.should_see("Input dimuat")
        await user.should_not_see(RESULT_TITLE[module])  # hasil lama dihapus
        _click(user, "Hitung")
        await user.should_see(RESULT_TITLE[module])
        changed = _metrics(user)
        assert changed != base_metrics

        # simpan lagi: isi file sama dengan yang dimuat
        _click(user, "Simpan")
        again = json.loads((await user.download.next(timeout=10)).content)
        assert again["inputs"] == data["inputs"]

        # hasil sama dengan hitungan langsung dari input file
        vals, _, _ = load_inputs(json.dumps(again), m.MODULE_NAME, m.ENUM_KEYS)
        _, res = m.MODULE.compute({**m.default_state(), **vals})
        assert res.status in changed

        _click(user, "Laporan")
        assert (await user.download.next(timeout=120)).content[:4] == b"%PDF"
    _sim(module, flow)


@pytest.mark.parametrize("module", MODULES)
def test_run_app_arguments(monkeypatch, module):
    from kft_calc.shared import nicegui_calc

    got = {}
    monkeypatch.setattr(nicegui_calc.ui, "run", lambda *a, **k: got.update(k))
    m = _ui(module)
    m.main(["--browser", "--port", "8600", "--no-show"])
    assert got["native"] is False and got["port"] == 8600 and not got["show"]
    m.main([])
    assert got["native"] is True and got["port"] == m.DEFAULT_PORT
