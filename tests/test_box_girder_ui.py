"""
UI NiceGUI box girder: logika state, halaman satu penampang, halaman batch.

Halaman diuji dengan simulasi pengguna NiceGUI (tanpa browser): klik tombol,
unggah file, tangkap unduhan.
"""

import asyncio
import json

import pytest
from nicegui import ui
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.testing.user_simulation import user_simulation
from test_box_girder_batch import FORCES_CSV, PROPS_CSV, SIG_CSV

from kft_calc import OutputFormat
from kft_calc.modules.box_girder import batch_ui
from kft_calc.modules.box_girder.context import build_report_context
from kft_calc.modules.box_girder.core import (
    BarMode,
    calculate_box_girder,
    parse_tendon_text,
)
from kft_calc.modules.box_girder.defaults import DEFAULT_TENDON_TEXT
from kft_calc.modules.box_girder.ui import build_app
from kft_calc.modules.box_girder.ui_logic import (
    ENUM_KEYS,
    MODULE_NAME,
    REPORT_TEMPLATE,
    build_input,
    default_state,
    header_info,
    tendon_rows,
    tendons_from_rows,
)
from kft_calc.shared.renderer import render_report
from kft_calc.shared.ui_state import dump_inputs, load_inputs


def _rows():
    return tendon_rows(parse_tendon_text(DEFAULT_TENDON_TEXT))


# ─── logika (tanpa tampilan) ────────────────────────────────────────────────


def test_default_calculation_ok():
    out = calculate_box_girder(build_input(default_state(), _rows()))
    assert out.status == "OK" and out.checks


def test_tendon_rows_skip_blank():
    rows = _rows() + [{"ID": "", "A_ps": None, "y_p": "", "x_p": None,
                       "f_pe": None}]
    assert len(tendons_from_rows(rows)) == len(_rows())


def test_bar_mode_selects_inputs():
    S = default_state()
    for mode in (BarMode.DIAMETER, BarMode.CHECK):
        S["in_bar_mode"] = mode
        assert build_input(S, _rows()).bar_mode == mode


def test_save_load_keeps_streamlit_keys():
    """Format .json sama dengan UI Streamlit lama (key in_*)."""
    S = default_state()
    S["in_fc"] = 45.0
    raw = dump_inputs(S, MODULE_NAME, {"tendons": _rows()})
    values, extra, notes = load_inputs(raw, MODULE_NAME, ENUM_KEYS)
    assert not notes and values["in_fc"] == 45.0
    assert values["in_moment_sign"] == S["in_moment_sign"]
    assert len(extra["tendons"]) == len(_rows())


def test_report_typ_builds():
    S = default_state()
    inp = build_input(S, _rows())
    ctx = build_report_context(inp, calculate_box_girder(inp), header_info(S),
                               S["in_element_id"])
    assert len(render_report(REPORT_TEMPLATE, ctx, OutputFormat.TYP)) > 1000


# ─── simulasi pengguna ──────────────────────────────────────────────────────


def _sim(flow):
    async def main():
        async with user_simulation(root=build_app) as user:
            await user.open("/")
            await flow(user)
    asyncio.run(main())


async def _wait(user, text: str, seconds: float = 60.0) -> None:
    await user.should_see(text, retries=int(seconds * 10))


def _click(user, label: str) -> None:
    """Klik tombol berlabel `label` (bukan teks/tooltip yang memuatnya)."""
    user.find(kind=ui.button, content=label).click()


async def _download(user, seconds: float = 120.0) -> bytes:
    return (await user.download.next(timeout=seconds)).content


async def _upload(user, marker: str, name: str, data: bytes) -> None:
    up = user.find(marker=marker).elements.pop()
    await up.handle_uploads([SmallFileUpload(name, "text/csv", data)])


async def _run_batch(user) -> None:
    for key, text in (("props", PROPS_CSV), ("forces", FORCES_CSV),
                      ("sig", SIG_CSV)):
        await _upload(user, f"csv-{key}", f"{key}.csv", text.encode("utf-8"))
    await _wait(user, "Perhitungan")
    _click(user, "Jalankan batch")
    await _wait(user, "Selesai:")


def _missing_help(user) -> list[str]:
    """Isian tanpa tooltip (tooltip menunjuk elemennya lewat prop target)."""
    els = list(user.client.elements.values())
    targets = {e.props.get("target") for e in els if isinstance(e, ui.tooltip)}
    kinds = (ui.number, ui.select, ui.checkbox, ui.input, ui.upload)
    return [e.props.get("label") or type(e).__name__ for e in els
            if isinstance(e, kinds)
            and not {f"#{e.html_id}", f'[for="{e.html_id}"]'} & targets]


def test_every_input_has_help():
    async def flow(user):
        await _run_batch(user)
        await _wait(user, "Laporan rinci")
        assert not _missing_help(user), _missing_help(user)
    _sim(flow)


def test_single_section_compute_save_load_report():
    async def flow(user):
        _click(user, "Hitung")
        await _wait(user, "Rekapitulasi pemeriksaan")
        await user.should_see("Resume tulangan")

        _click(user, "Simpan")
        data = json.loads(await _download(user, 10))
        assert data["module"] == MODULE_NAME and data["inputs"]["in_M_u"] > 0
        data["inputs"]["in_M_u"] = 123456.0
        data["inputs"]["in_station"] = "STA-UJI"
        await _upload(user, "open-json", "in.json",
                      json.dumps(data).encode("utf-8"))
        await _wait(user, "Input dimuat")
        assert any(getattr(e, "value", None) == "STA-UJI"
                   for e in user.find(kind=ui.input).elements)
        assert any(getattr(e, "value", None) == 123456.0
                   for e in user.find(kind=ui.number).elements)

        _click(user, "Laporan")
        assert (await _download(user))[:4] == b"%PDF"
    _sim(flow)


def test_batch_page_flow(monkeypatch):
    """Batch: jalan, unduhan dibuat saat diklik, kop dipakai di lembar gambar,
    verifikasi tulangan terpasang, ZIP laporan."""
    calls = {"xlsx": 0}
    seen = {}
    real_x, real_s = batch_ui.to_excel, batch_ui.sheets_pdf

    def xlsx(res):
        calls["xlsx"] += 1
        return real_x(res)

    def sheets(res, header, basis="design", **kw):
        seen.update(header, basis=basis)
        return real_s(res, header, basis=basis, **kw)

    monkeypatch.setattr(batch_ui, "to_excel", xlsx)
    monkeypatch.setattr(batch_ui, "sheets_pdf", sheets)

    async def flow(user):
        await _run_batch(user)
        await _wait(user, "Diagram per bagian")
        assert calls["xlsx"] == 0  # tidak dibangun sebelum diminta

        _click(user, "Excel ringkasan")
        assert (await _download(user))[:2] == b"PK" and calls["xlsx"] == 1

        project = max((e for e in user.find(kind=ui.input).elements
                       if e.props.get("label") == "Proyek"),
                      key=lambda e: e.id)  # kop halaman batch (dibuat terakhir)
        project.value = "Jembatan Uji"
        _click(user, "PDF lembar gambar")
        assert (await _download(user))[:4] == b"%PDF"
        assert seen["project"] == "Jembatan Uji" and seen["basis"] == "design"

        basis = next(e for e in user.find(kind=ui.toggle).elements
                     if "installed" in e.options)
        basis.value = "installed"  # simulasi klik pilihan toggle
        await _wait(user, "Hitung ulang dengan tulangan envelope")
        _click(user, "Hitung ulang dengan tulangan envelope")
        await _wait(user, "Verifikasi tulangan terpasang")

        _click(user, "ZIP PDF section kritis")
        assert (await _download(user, 180))[:2] == b"PK"
    _sim(flow)


@pytest.mark.parametrize("native", [False])
def test_run_app_arguments(monkeypatch, native):
    from kft_calc.modules.box_girder import ui as ui_mod

    got = {}
    monkeypatch.setattr(ui_mod.ui, "run", lambda *a, **k: got.update(k))
    ui_mod.main(["--browser", "--port", "8600", "--no-show"])
    assert got["native"] is native and got["port"] == 8600 and not got["show"]
    ui_mod.main([])
    assert got["native"] is True and got["window_size"]
