"""
Kerangka aplikasi NiceGUI untuk modul hitungan sederhana (satu halaman).

Dipakai confinement dan punching shear: header dengan Buka/Simpan/Hitung/
Laporan, input di kiri, pratinjau notasi dan hasil di kanan. Modul hanya
memberi isian, gambar notasi, fungsi hitung, tampilan hasil, dan konteks
laporan. File `.json` memakai key `in_*` yang sama dengan UI Streamlit lama.

Tidak ada kalkulasi rekayasa di sini.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from nicegui import run, ui

from kft_calc import OutputFormat, build_output_filename
from kft_calc.shared import nicegui_kit as kit
from kft_calc.shared.renderer import render_report
from kft_calc.shared.ui_state import dump_inputs, file_stem, load_inputs

REPORT_FIELDS = (
    ("element_id", "ID elemen (nama file)"),
    ("client", "Klien"),
    ("project", "Proyek"),
    ("project_number", "No. proyek"),
    ("job", "No. pekerjaan"),
    ("version", "Versi"),
    ("engineer", "Engineer"),
    ("checked_by", "Checked by"),
    ("reviewer", "Reviewer"),
)

REPORT_DEFAULTS = {
    "in_client": "Client", "in_project": "Project", "in_project_number": "0001",
    "in_job": "001", "in_version": "V1", "in_engineer": "KFT",
    "in_checked_by": "AD", "in_reviewer": "AD",
    "in_output_format": OutputFormat.PDF,
}


def header_info(S: dict) -> dict[str, str]:
    """Kop laporan dari state (tanggal hari ini)."""
    keys = [k for k, _ in REPORT_FIELDS if k != "element_id"]
    info = {k: S[f"in_{k}"] for k in keys}
    info["date"] = datetime.now().strftime("%d/%m/%Y")
    return info


def apply_loaded(S: dict, base: dict, values: dict[str, Any]) -> list[str]:
    """Tulis nilai file ke state; kembalikan key yang tidak dikenal."""
    unknown = []
    for k, v in values.items():
        if k not in base:
            unknown.append(k)
            continue
        if isinstance(base[k], float) and isinstance(v, int) and not isinstance(
                v, bool):
            v = float(v)
        S[k] = v
    return unknown


def kv_table(title: str, rows: list[tuple[str, str, str]],
             third: str = "Keterangan") -> None:
    """Tabel Parameter | Nilai | (Keterangan/Referensi)."""
    ui.label(title).classes("kc-title")
    ui.table(rows=[{"p": p, "v": v, "k": k} for p, v, k in rows], columns=[
        {"name": "p", "label": "Parameter", "field": "p", "align": "left"},
        {"name": "v", "label": "Nilai", "field": "v", "align": "right"},
        {"name": "k", "label": third, "field": "k", "align": "left"},
    ], row_key="p").props("dense flat").classes("w-full")


def status_banner(ok: bool, text: str) -> None:
    color = "positive" if ok else "negative"
    with ui.card().classes(f"kc-card w-full bg-{color} text-white p-3"):
        with ui.row().classes("items-center no-wrap gap-2"):
            ui.icon("check_circle" if ok else "error", size="22px")
            ui.label(text).classes("text-sm")


@dataclass
class CalcModule:
    """Isi aplikasi satu modul."""

    module: str  # nama modul (file .json, nama file laporan)
    title: str  # judul jendela/header
    subtitle: str
    help: dict[str, str]
    template: Path
    default_state: Callable[[], dict]
    enum_keys: dict[str, type[Enum]]
    inputs: Callable[[dict], None]  # bangun isian (di dalam panel kiri)
    preview: Callable[[dict], str]  # SVG notasi dari state
    preview_title: str
    compute: Callable[[dict], tuple[Any, Any]]  # (input, hasil); raise bila invalid
    show: Callable[[Any, Any], None]  # tampilkan hasil (di dalam kolom kanan)
    report_context: Callable[[Any, Any, dict], dict]
    port: int


def report_inputs(S: dict, help: dict[str, str]) -> None:
    """Isian kop laporan + format output (sama untuk semua modul)."""
    kit.section("Informasi laporan")
    with ui.grid(columns=2).classes("w-full gap-2"):
        for key, label in REPORT_FIELDS:
            kit.text(S, f"in_{key}", label, help.get(key))
    kit.section("Format output")
    ui.toggle({OutputFormat.PDF: "PDF", OutputFormat.TYP: "Typst (.typ)"}) \
        .bind_value(S, "in_output_format").props("dense no-caps") \
        .tooltip(help.get("output_format", ""))


def build_page(m: CalcModule) -> None:
    """Halaman lengkap: header, input, pratinjau, hasil."""
    kit.setup_theme()
    dark = ui.dark_mode()
    S = m.default_state()
    cur: dict = {"inp": None, "res": None, "sig": None}

    def placeholder():
        """Hasil dikosongkan (awal, atau setelah input dimuat dari file)."""
        cur.update(inp=None, res=None)
        result_box.clear()
        with result_box:
            with ui.card().classes("kc-card w-full items-center p-8"):
                ui.icon("calculate", size="40px").classes("text-grey-5")
                ui.label("Isi input di kiri, lalu klik Hitung.").classes(
                    "text-grey-7")
        report_btn.disable()

    async def compute():
        try:
            inp, res = m.compute(S)
        except Exception as e:  # noqa: BLE001 - pesan validasi pydantic
            ui.notify(f"Input tidak valid: {e}", type="negative", multi_line=True,
                      close_button="OK", timeout=0)
            return
        cur.update(inp=inp, res=res)
        result_box.clear()
        with result_box:
            m.show(inp, res)
        report_btn.enable()
        ok = getattr(res, "status", "OK") == "OK"
        ui.notify("Selesai: " + ("OK" if ok else "NOT OK"),
                  type="positive" if ok else "warning")

    async def report():
        if cur["res"] is None:
            ui.notify("Hitung dulu.", type="warning")
            return
        fmt = OutputFormat(S["in_output_format"])
        ctx = m.report_context(cur["inp"], cur["res"], header_info(S))
        note = ui.notification("Menyusun laporan...", spinner=True, timeout=None)
        try:
            data = await run.io_bound(render_report, m.template, ctx, fmt)
        except Exception as e:  # noqa: BLE001
            note.dismiss()
            ui.notify(f"Gagal membuat laporan: {e}. Coba format Typst (.typ) "
                      "lalu kompilasi manual.", type="negative", multi_line=True,
                      close_button="OK", timeout=0)
            return
        note.dismiss()
        await kit.save_bytes(data, build_output_filename(
            m.module, S["in_element_id"], fmt))

    async def save():
        stem = file_stem(m.module, S["in_project"], S["in_element_id"])
        await kit.save_bytes(dump_inputs(S, m.module), f"{stem}.json")

    async def on_upload(e):
        raw = await e.file.read()
        try:
            values, _, notes = load_inputs(raw, m.module, m.enum_keys)
        except ValueError as err:
            ui.notify(str(err), type="negative", multi_line=True)
            return
        unknown = apply_loaded(S, m.default_state(), values)
        placeholder()
        open_dlg.close()
        msg = f"Input dimuat ({len(values)} nilai)."
        if notes or unknown:
            msg += f" {len(notes) + len(unknown)} diabaikan."
        ui.notify(msg, type="positive")

    with ui.header(elevated=True).classes(
            "items-center gap-3 px-5 py-1 bg-secondary"):
        ui.icon("architecture", size="28px").classes("text-accent")
        with ui.column().classes("gap-0"):
            ui.label(f"kft-calc  ·  {m.title}").classes("text-lg font-semibold")
            ui.label(m.subtitle).classes("text-xs opacity-70")
        ui.space()
        ui.button("Buka", icon="folder_open", on_click=lambda: open_dlg.open()) \
            .props("flat color=white").tooltip(m.help["io_load"])
        ui.button("Simpan", icon="save", on_click=save) \
            .props("flat color=white").tooltip(m.help["io_save"])
        ui.separator().props("vertical dark").classes("mx-1")
        ui.button("Hitung", icon="calculate", on_click=compute) \
            .props("unelevated color=accent text-color=black")
        report_btn = ui.button("Laporan", icon="picture_as_pdf", on_click=report) \
            .props("unelevated color=white text-color=secondary") \
            .tooltip("Laporan PDF/Typst; format dipilih di panel kiri")
        report_btn.disable()
        ui.button(icon="dark_mode", on_click=dark.toggle) \
            .props("flat round color=white").tooltip("Tema gelap / terang")

    with ui.dialog() as open_dlg, ui.card().classes("w-96"):
        ui.label("Buka file input (.json)").classes("text-base font-semibold")
        ui.label("File simpanan kft-calc modul ini (termasuk versi lama).") \
            .classes("text-xs text-grey-7")
        ui.upload(on_upload=on_upload, auto_upload=True).props(
            "accept=.json flat bordered").classes("w-full").mark(
            "open-json").tooltip(m.help["io_load"])

    with ui.splitter(value=34, limits=(25, 55)).classes("w-full").style(
            "height: calc(100vh - 64px)") as split:
        with split.before:
            with ui.column().classes("w-full h-full overflow-auto p-4 gap-2"):
                m.inputs(S)
                report_inputs(S, m.help)
        with split.after:
            with ui.column().classes("w-full h-full overflow-auto p-4 gap-4"):
                with ui.card().classes("kc-card w-full"):
                    ui.label(m.preview_title).classes("text-base font-semibold")
                    preview = ui.html("", sanitize=False).classes("kc-svg w-full")
                result_box = ui.column().classes("w-full gap-4")
                placeholder()

    def refresh_preview():
        sig = tuple(sorted((k, str(v)) for k, v in S.items()))
        if sig == cur["sig"]:
            return
        cur["sig"] = sig
        try:
            preview.set_content(m.preview(S))
        except Exception as e:  # noqa: BLE001 - input sementara belum valid
            preview.set_content(f"<div class='text-negative text-sm'>Gambar notasi "
                                f"belum bisa dibuat dari input ini: {e}</div>")

    ui.timer(0.4, refresh_preview)


def run_app(m: CalcModule, native: bool = True, port: int | None = None,
            show: bool = True) -> None:
    ui.run(lambda: build_page(m), title=f"kft-calc · {m.title}", favicon="🏗️",
           port=port or m.port, native=native,
           window_size=(1400, 900) if native else None, reload=False,
           show=show and not native, show_welcome_message=False, language="id",
           reconnect_timeout=30)


def main(m: CalcModule, argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=f"kft-calc {m.title} (NiceGUI)")
    p.add_argument("--browser", action="store_true",
                   help="buka di tab browser, bukan jendela desktop")
    p.add_argument("--port", type=int, default=m.port)
    p.add_argument("--no-show", action="store_true",
                   help="mode browser: jangan buka browser otomatis")
    a = p.parse_args(argv)
    run_app(m, native=not a.browser, port=a.port, show=not a.no_show)
