"""
Halaman batch (NiceGUI): desain tulangan semua section x kombinasi dari 3 CSV.

Dipanggil dari ui.py (tab "Batch semua section"). Pekerjaan berat (batch,
plot, Excel, PDF) berjalan di thread terpisah sehingga jendela tetap responsif;
file dibuat saat tombolnya diklik. Tidak ada kalkulasi rekayasa di sini.
"""

from __future__ import annotations

import io
import threading

import pandas as pd
from nicegui import run, ui

from kft_calc.modules.box_girder.batch import (
    LOW_FPE_POLICIES,
    ZONE_LABEL,
    BatchSettings,
    bars_text,
    envelope_wide,
    read_fcpe,
    read_forces,
    read_properties,
    run_batch,
    verify_installed,
)
from kft_calc.modules.box_girder.batch_figures import (
    build_batch_figures,
    build_capacity_figures,
)
from kft_calc.modules.box_girder.batch_full import full_excel
from kft_calc.modules.box_girder.batch_output import (
    CRITERIA,
    RATIO_CAP,
    critical_cases,
    reports_zip,
    sample_cases,
    section_force_table,
    summary_pdf,
    to_excel,
)
from kft_calc.modules.box_girder.batch_sheets import (
    sheet_header,
    sheets_pdf,
)
from kft_calc.modules.box_girder.batch_spaghetti import (
    build_ratio_figures,
    build_spaghetti_figures,
    build_zone_spaghetti,
)
from kft_calc.modules.box_girder.core import (
    BAR_DIAMETERS,
    BarMode,
    SegmentType,
    ShearProcedure,
)
from kft_calc.modules.box_girder.figures import fig_input_geometry
from kft_calc.modules.box_girder.ui_help import HELP
from kft_calc.shared import nicegui_kit as kit
from kft_calc.shared.nicegui_kit import Progress, progress_bar, save_bytes, section

XLSX = "box_girder_batch_{mode}.xlsx"
CSV_KINDS = (  # key, label, help
    ("props", "Design properties (CSV)", "up_props"),
    ("forces", "Gaya ultimate (CSV)", "up_forces"),
    ("sig", "Tegangan PR / f_cpe (CSV)", "up_sig"),
)
BAR_INPUTS = (  # key s, key D, label, D bawaan
    ("s_slab_bar", "D_slab_bar", "Pelat", 32.0),
    ("s_web_bar", "D_web_bar", "Web A_l", 22.0),
    ("s", "d_stirrup", "Sengkang", 19.0),
    ("s_at", "D_at", "A_t pelat", 16.0),
)
HEADER_FIELDS = (  # field, label, help
    ("project", "Proyek", "sh_project"), ("client", "Klien", "sh_client"),
    ("project_number", "No. proyek", "sh_project_number"),
    ("job", "No. pekerjaan", "sh_job"),
    ("drawing_prefix", "Prefiks no. gambar", "sh_prefix"),
    ("revision", "Revisi", "sh_revision"),
    ("version", "Versi dokumen", "sh_version"), ("date", "Tanggal", "sh_date"),
    ("engineer", "Dibuat", "sh_engineer"), ("checked_by", "Diperiksa", "sh_checked"),
    ("reviewer", "Disetujui", "sh_reviewer"),
    ("status_text", "Status (opsional, teks merah di kop)", "sh_status"),
)
CAP_NOTES = {
    "governing": "Tiap station: kombinasi penentu (rasio gaya/tahanan terbesar); "
                 "momen positif dan negatif dicari terpisah (dua garis, sumbu "
                 "dibalik). Torsi di bawah 0.25 φT_cr boleh diabaikan dan tidak "
                 "ditandai.",
    "spaghetti": "Garis tipis biru: gaya tiap kombinasi (oranye = kombinasi E / "
                 "gempa). Merah tegas / putus-putus: tahanan maksimum / minimum "
                 "antar kombinasi (φM_n bergantung N_u, φT_n memakai sisa kaki "
                 "sengkang setelah geser kombinasi itu); hitam: tahanan kombinasi "
                 "penentu, jadi garis tipis di atas garis hitam belum tentu gagal. "
                 "Lingkaran ungu: kombinasi yang gayanya > tahanannya sendiri, "
                 "silang hitam: tahanannya. Momen dipisah positif/negatif, sumbu "
                 "dibalik (momen negatif di atas).",
    "ratio": "Setiap kombinasi dibagi tahanannya sendiri: di atas garis 1.0 tidak "
             "OK, di bawahnya aman terhadap gaya tersebut (pemeriksaan lain, mis. "
             "tulangan longitudinal atau minimum, tidak termasuk). Torsi di bawah "
             "0.25 φT_cr boleh diabaikan (rasio 0). Lingkaran kosong: di atas "
             "skala, termasuk tahanan = 0.",
}

# Cache hasil turunan per hasil batch (dibuang saat batch baru dijalankan).
_CACHE: dict = {}
_PLOT_LOCK = threading.Lock()  # matplotlib/pyplot tidak aman antar-thread


def _cached(res, name: str, build):
    key = (id(res), name)
    if key not in _CACHE:
        with _PLOT_LOCK:
            if key not in _CACHE:
                _CACHE[key] = build()
    return _CACHE[key]


def _drop_cache(res, *names: str) -> None:
    for n in names:
        _CACHE.pop((id(res), n), None)


def default_batch_state() -> dict:
    B = {
        "fc": 50.0, "fy": 420.0, "fpu": 1860.0, "fpe": 1100.0, "low_fpe": "ignore",
        "phi_flex": 1.0, "phi_v": 0.90, "phi_c": 0.75,
        "seg": SegmentType.NON_SEGMENTAL, "proc": ShearProcedure.GENERAL,
        "ds_off": 100.0, "cover": 50.0, "d_duct": 100.0, "n_legs": 2,
        "n_legs_max": 6, "grouted": True, "mode": BarMode.SPACING,
    }
    for ks, kd, _, d0 in BAR_INPUTS:
        B[ks], B[kd] = 100.0, d0
    return B


def settings_from_state(B: dict) -> BatchSettings:
    mode = BarMode(B["mode"])
    seg = SegmentType(B["seg"])
    proc = (ShearProcedure.GENERAL if seg == SegmentType.NON_SEGMENTAL
            else ShearProcedure(B["proc"]))
    bars = {}
    for ks, kd, _, _ in BAR_INPUTS:
        if mode == BarMode.SPACING:
            bars[ks] = float(B[ks])
        else:
            bars[kd] = float(B[kd])
    n_legs = int(B["n_legs"])
    return BatchSettings(
        fc=B["fc"], fy=B["fy"], fpu=B["fpu"], fpe=B["fpe"],
        phi_flexure_max=B["phi_flex"], phi_v=B["phi_v"], phi_c=B["phi_c"],
        segment_type=seg, shear_procedure=proc, bar_mode=mode,
        d_s_offset=B["ds_off"], cover=B["cover"], d_duct=B["d_duct"],
        duct_grouted=B["grouted"], low_fpe=B["low_fpe"], n_legs=n_legs,
        n_legs_max=max(int(B["n_legs_max"]), n_legs), **bars)


def read_inputs(files: dict, settings: BatchSettings):
    """(sections, forces, fcpe) dari isi tiga CSV (bytes)."""
    def df(k):
        return pd.read_csv(io.BytesIO(files[k]), encoding="utf-8-sig")

    return (read_properties(df("props")), read_forces(df("forces")),
            read_fcpe(df("sig"), settings.fcpe_load))


def _records(df: pd.DataFrame) -> list[dict]:
    return df.astype(object).where(df.notna(), None).to_dict("records")


def _width(header: str) -> int:
    """Lebar minimum kolom agar judul tidak terpotong."""
    return max(80, 7 * len(header) + 40)


def _grid(df: pd.DataFrame, height: int = 360, **opts):
    """Tabel AG Grid; tabel pendek menyesuaikan tinggi isinya."""
    cols = [{"field": c, "headerName": c, "minWidth": _width(c)} for c in df.columns]
    short = len(df) <= 10
    grid = ui.aggrid({
        "columnDefs": cols, "rowData": _records(df),
        "defaultColDef": {"sortable": True, "resizable": True, "filter": True,
                          "flex": 1},
        "suppressFieldDotNotation": True,
        **({"domLayout": "autoHeight"} if short else {}), **opts,
    }, theme="quartz").classes("w-full")
    return grid if short else grid.style(f"height: {height}px")


def _svg_tabs(figs: dict, labels: dict | None = None) -> None:
    if not figs:
        ui.label("Tidak ada plot.").classes("text-grey-7")
        return
    with ui.tabs().props("dense align=left no-caps") as tabs:
        items = [(ui.tab(str(k), (labels or {}).get(k, str(k))), v)
                 for k, v in figs.items()]
    with ui.tab_panels(tabs, value=items[0][0]).props(
            "transition-duration=0").classes("w-full"):
        for tab, content in items:
            with ui.tab_panel(tab):
                kit.svg(content)


def _set(target: dict, key: str, value, then):
    """Simpan pilihan lalu jalankan `then` (boleh async)."""
    target[key] = value
    return then()


async def _busy(message: str, fn, *args, **kwargs):
    """Jalankan fn di thread dengan notifikasi spinner; error -> notifikasi."""
    note = ui.notification(message, spinner=True, timeout=None)
    try:
        return await run.io_bound(fn, *args, **kwargs)
    except Exception as e:  # noqa: BLE001
        ui.notify(f"Gagal: {e}", type="negative", multi_line=True,
                  close_button="OK", timeout=0)
        return None
    finally:
        note.dismiss()


def _settings_form(B: dict) -> None:
    def n(key, label, step, help_key, lo=None, hi=None, fmt=None):
        return kit.num(B, key, label, step, fmt, HELP[help_key], lo, hi)

    with ui.row().classes("w-full no-wrap gap-6 items-start"):
        with ui.column().classes("grow basis-0 gap-2"):
            section("Material")
            n("fc", "f'c (MPa)", 5.0, "fc", 1.0, 103.0)
            n("fy", "f_y (MPa)", 10.0, "fy", 1.0, 700.0)
            n("fpu", "f_pu (MPa)", 10.0, "fpu", 1.0, 2500.0)
            n("fpe", "f_pe cadangan, tendon tanpa fpe (MPa)", 10.0, "b_fpe",
              1.0, 2000.0)
            kit.select(B, "low_fpe", LOW_FPE_POLICIES,
                       "Tendon dengan f_pe < 0.5 f_pu", HELP["b_lowfpe"])
        with ui.column().classes("grow basis-0 gap-2"):
            section("Faktor dan prosedur")
            n("phi_flex", "φ lentur maks", 0.05, "phi_flexure_max", 0.75, 1.0,
              "%.2f")
            n("phi_v", "φ_v", 0.05, "phi_v", 0.01, 1.0, "%.2f")
            n("phi_c", "φ_c", 0.05, "phi_c", 0.01, 1.0, "%.2f")
            kit.select(B, "seg", {s: s.value for s in SegmentType},
                       "Jenis konstruksi", HELP["segment_type"])
            kit.select(B, "proc", {p: p.value for p in ShearProcedure},
                       "Prosedur geser/torsi", HELP["shear_procedure"]
                       + " Non-segmental selalu memakai 5.7.3.")
        with ui.column().classes("grow basis-0 gap-2"):
            section("Penempatan")
            n("ds_off", "d_s = H - offset; offset (mm)", 5.0, "b_dsoff", 10.0,
              500.0)
            n("cover", "Selimut ke sengkang (mm)", 5.0, "b_cover", 10.0, 150.0)
            n("d_duct", "Diameter duct web (mm)", 5.0, "d_duct", 0.0, 300.0)
            with ui.row().classes("w-full no-wrap gap-2"):
                n("n_legs", "Kaki sengkang per web (min)", 1, "n_legs", 2, 12,
                  "%.0f")
                n("n_legs_max", "Maks kaki per web", 1, "n_legs_max", 2, 12,
                  "%.0f")
            kit.check(B, "grouted", "Duct grouted", HELP["duct_grouted"])
    section("Mode penulangan (desain)")
    ui.toggle({BarMode.SPACING: "Input spasi → output diameter",
               BarMode.DIAMETER: "Input diameter → output spasi (bulat 50 mm)"}) \
        .bind_value(B, "mode").props("dense no-caps").tooltip(HELP["b_mode"])
    with ui.row().classes("w-full no-wrap gap-3"):
        for ks, kd, lab, _ in BAR_INPUTS:
            with ui.column().classes("grow basis-0"):
                kit.num(B, ks, f"s {lab} (mm)", 25.0, None, HELP["bar_s"], 50.0,
                        450.0 if ks == "s_web_bar" else 1000.0) \
                    .bind_visibility_from(B, "mode",
                                          backward=lambda v: v == BarMode.SPACING)
                kit.select(B, kd, {d: f"D{d:.0f}" for d in BAR_DIAMETERS},
                           f"D {lab}", HELP["bar_D"]).bind_visibility_from(
                    B, "mode", backward=lambda v: v == BarMode.DIAMETER)


# ─── halaman ────────────────────────────────────────────────────────────────


def build_batch() -> None:
    B = default_batch_state()
    H = sheet_header()  # kop lembar gambar dan PDF (tidak disimpan ke .json)
    files: dict = {}
    data: dict = {}  # res, forces, fcpe, sections

    with ui.column().classes("w-full max-w-screen-2xl mx-auto p-4 gap-4"):
        # ── data ──
        with ui.card().classes("kc-card w-full"):
            ui.label("Batch desain tulangan semua section").classes(
                "text-lg font-semibold")
            ui.label("Upload tiga CSV dari model. Setiap section (I dan J) dihitung "
                     "untuk semua kombinasi dalam mode desain; tiap bagian tulangan "
                     "diambil envelope-nya. Konvensi: My+ = momen positif, Axial "
                     "tarik +, V_p = 0, f_cpe = rata-rata Sig-xx PR di serat tarik "
                     "(tarik → 0).").classes("text-sm text-grey-8")
            with ui.row().classes("w-full no-wrap gap-3"):
                for key, label, help_key in CSV_KINDS:
                    with ui.column().classes("grow basis-0 gap-1"):
                        up = ui.upload(label=label, auto_upload=True, max_files=1,
                                       on_upload=lambda e, k=key: _got(e, k)) \
                            .props("accept=.csv flat bordered").classes("w-full")
                        up.mark(f"csv-{key}").tooltip(HELP[help_key])
            with ui.expansion("Notasi kolom CSV design properties",
                              icon="help_outline").classes("w-full"):
                kit.svg(fig_input_geometry(
                    {"h": 3000.0, "b_top": 11200.0, "t_top": 400.0,
                     "b_bot": 6300.0, "t_bot": 400.0, "t_web": 600.0,
                     "d_duct": 100.0}, csv_names=True))
                ui.label("Kolom tendon per ID: 'Aps <ID>' (mm2), 'yp <ID>' dari "
                         "serat atas, 'xp <ID>' dari centerline (kiri negatif), "
                         "'fpe <ID>' (MPa). Lihat tab Tendon di halaman Satu "
                         "penampang untuk gambar asal pengukuran.").classes(
                    "text-xs text-grey-7")

        # ── pengaturan ──
        with ui.card().classes("kc-card w-full"):
            with ui.expansion("Pengaturan batch", icon="tune", value=True).classes(
                    "w-full"):
                _settings_form(B)

        # ── ringkasan input + jalankan ──
        info = ui.row().classes("w-full gap-3 no-wrap")
        with info:
            ui.label("Upload ketiga file CSV untuk menjalankan batch.").classes(
                "text-grey-7")
        run_btn = ui.button("Jalankan batch", icon="play_arrow",
                            on_click=lambda: _run()).props(
            "unelevated color=accent text-color=black size=lg").classes("w-full")
        run_btn.disable()
        run_area = ui.column().classes("w-full")
        results = ui.column().classes("w-full gap-4")

    async def _got(e, key: str) -> None:
        files[key] = await e.file.read()
        await _refresh_info()

    async def _refresh_info() -> None:
        if not all(k in files for k, _, _ in CSV_KINDS):
            return
        try:
            secs, forces, fcpe = await run.io_bound(
                read_inputs, files, settings_from_state(B))
        except Exception as e:  # noqa: BLE001
            info.clear()
            with info:
                ui.label(f"Gagal membaca CSV: {e}").classes("text-negative")
            run_btn.disable()
            return
        data.update(sections=secs, forces=forces, fcpe=fcpe)
        loads = sorted({f["load"] for fl in forces.values() for f in fl})
        info.clear()
        with info:
            kit.metric("Section", f"{len(secs)}")
            kit.metric("Kombinasi", f"{len(loads)}")
            n_runs = sum(len(forces.get(s.key, [])) for s in secs)
            kit.metric("Perhitungan", f"{n_runs:,}")
            kit.metric("Tanpa tendon (beton bertulang)",
                       f"{sum(1 for s in secs if not s.tendons)}")
        run_btn.enable()

    async def _run() -> None:
        try:
            settings = settings_from_state(B)
            secs, forces, fcpe = await run.io_bound(read_inputs, files, settings)
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Input tidak valid: {e}", type="negative", multi_line=True)
            return
        prog = Progress()
        run_btn.disable()
        with run_area:
            bar = progress_bar(prog)
        try:
            res = await run.io_bound(run_batch, secs, forces, fcpe, settings,
                                     progress=prog)
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Batch gagal: {e}", type="negative", multi_line=True)
            return
        finally:
            bar.delete()
            run_btn.enable()
        _CACHE.clear()
        data.update(res=res, forces=forces, fcpe=fcpe)
        _show_results(results, res, forces, fcpe, H)


# ─── hasil ──────────────────────────────────────────────────────────────────


def _show_results(box, res, forces, fcpe, H: dict) -> None:
    box.clear()
    mode = res.settings.bar_mode.value
    view = {"zone": "envelope", "basis": "design", "cap": "governing"}
    with box:
        n_bad = int((res.runs.status != "OK").sum()) if not res.runs.empty else 0
        with ui.card().classes("kc-card w-full"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("task_alt", size="24px").classes(
                    "text-positive" if not n_bad else "text-warning")
                ui.label(f"Selesai: {len(res.runs):,} perhitungan, {n_bad:,} tidak "
                         f"OK, {len(res.errors)} error.").classes("kc-title")
            for w in res.warnings:
                ui.label(f"⚠ {w}").classes("text-sm text-warning")
            for e in res.errors[:20]:
                ui.label(f"✖ {e}").classes("text-sm text-negative")

        with ui.card().classes("kc-card w-full"):
            ui.label("Ringkasan per bagian (maksimum seluruh stationing)").classes(
                "kc-title")
            summ = res.summary.copy()
            if not summ.empty:
                summ["Penulangan"] = [bars_text(r.D, r.s, r.n, r.zone,
                                                getattr(r, "bundle", 1))
                                      for r in summ.itertuples()]
                _grid(summ[["bagian", "Penulangan", "A_req", "station", "elem",
                            "part", "load", "n_bad"]].rename(columns={
                                "bagian": "Bagian", "A_req": "Perlu (mm²)",
                                "station": "Station", "load": "Kombinasi",
                                "n_bad": "Tidak OK"}), height=300)
            ui.label("Envelope penulangan per section").classes("kc-title mt-2")
            _grid(_cached(res, "env_wide", lambda: envelope_wide(res.envelope)),
                  height=420)

        # ── diagram per bagian ──
        with ui.card().classes("kc-card w-full"):
            with ui.row().classes("w-full items-center"):
                ui.label("Diagram per bagian").classes("kc-title")
                ui.space()
                ui.toggle({"envelope": "Envelope + penulangan",
                           "spaghetti": "Spaghetti (semua kombinasi)"},
                          value=view["zone"], on_change=lambda e: _set(
                              view, "zone", e.value, _zone)) \
                    .props("dense no-caps")
            zone_note = ui.label().classes("text-xs text-grey-7")
            zone_box = ui.column().classes("w-full")

        # ── gaya vs tahanan ──
        with ui.card().classes("kc-card w-full"):
            with ui.row().classes("w-full items-center gap-4"):
                ui.label("Gaya terfaktor vs tahanan terfaktor (M, V, T)").classes(
                    "kc-title")
                ui.space()
                ui.toggle({"design": "Hasil desain per kombinasi",
                           "installed": "Tulangan envelope terpasang"},
                          value=view["basis"], on_change=lambda e: _set(
                              view, "basis", e.value, _cap)) \
                    .props("dense no-caps").tooltip(
                    "Dasar tahanan untuk plot, tabel gaya penentu, PDF ringkasan, "
                    "dan lembar gambar.")
                ui.toggle({"governing": "Kombinasi penentu",
                           "spaghetti": "Spaghetti", "ratio": "Rasio"},
                          value=view["cap"], on_change=lambda e: _set(
                              view, "cap", e.value, _cap)) \
                    .props("dense no-caps")
            cap_box = ui.column().classes("w-full")

        # ── unduhan ──
        with ui.card().classes("kc-card w-full"):
            ui.label("Unduh").classes("kc-title")
            with ui.expansion("Kop lembar gambar dan laporan",
                              icon="badge").classes("w-full"):
                with ui.grid(columns=4).classes("w-full gap-2"):
                    for f, label, help_key in HEADER_FIELDS[:-1]:
                        kit.text(H, f, label, HELP[help_key])
                kit.text(H, "status_text", HEADER_FIELDS[-1][1],
                         HELP[HEADER_FIELDS[-1][2]])
            ui.label("File dibuat saat tombol diklik; untuk ribuan perhitungan "
                     "bisa memakan ±10-40 detik.").classes("text-xs text-grey-7")
            with ui.row().classes("w-full gap-2"):
                ui.button("Excel ringkasan", icon="table_view", on_click=lambda: _dl(
                    "Menulis Excel ringkasan...", lambda: to_excel(res),
                    XLSX.format(mode=mode))).props("outline").tooltip(
                    HELP["dl_excel"])
                ui.button("PDF ringkasan", icon="picture_as_pdf", on_click=lambda: _dl(
                    "Menyusun PDF ringkasan...",
                    lambda: summary_pdf(res, sheet_header(**H),
                                        basis=_basis()),
                    f"box_girder_batch_{mode}.pdf")).props("outline").tooltip(
                    HELP["dl_pdf"])
                ui.button("PDF lembar gambar", icon="architecture",
                          on_click=lambda: _dl(
                              "Menyusun lembar gambar...",
                              lambda: sheets_pdf(res, sheet_header(**H),
                                                 basis=_basis()),
                              f"box_girder_batch_{mode}_lembar.pdf")) \
                    .props("outline").tooltip(HELP["sh_make"])
                ui.button("Excel output lengkap", icon="dataset", on_click=lambda: _dl(
                    "Menulis Excel output lengkap...", lambda: full_excel(res),
                    f"box_girder_batch_{mode}_lengkap.xlsx")).props(
                    "outline").tooltip(
                    "Satu sheet per kategori (Input, Penampang, Lentur, Geser, "
                    "Torsi, Cek, ...), satu baris per section x kombinasi. Sheet "
                    "'Terpasang - ...' ikut bila verifikasi tulangan envelope "
                    "terpasang sudah dijalankan.")

        # ── laporan rinci ──
        with ui.card().classes("kc-card w-full"):
            ui.label("Laporan rinci (format laporan satu penampang)").classes(
                "kc-title")
            report_box = ui.column().classes("w-full gap-2")

    def _basis() -> str:
        return ("installed" if view["basis"] == "installed"
                and res.installed is not None else "design")

    async def _dl(message: str, build, filename: str) -> None:
        payload = await _busy(message, build)
        if payload:
            await save_bytes(payload, filename)

    async def _zone() -> None:
        kind = view["zone"]
        stations = [s.station for s in res.sections]
        if kind == "spaghetti":
            def build():
                return build_zone_spaghetti(res.detail, res.envelope, stations)
            name = "zone_spag"
            zone_note.set_text(
                "Garis tipis: kebutuhan tiap kombinasi (oranye = kombinasi E / "
                "gempa). Merah tegas: terpasang; biru tua: envelope kebutuhan; "
                "lingkaran ungu / silang hitam: kebutuhan / terpasang tidak OK. "
                "Transversal diplot sebagai A/s (mm²/mm). Titik kosong (abu-abu) = "
                "tulangan tidak perlu di station itu.")
        else:
            def build():
                return build_batch_figures(res.envelope, mode, stations)
            name = f"zone_{mode}"
            zone_note.set_text(
                "Titik kosong (abu-abu) = tulangan bagian tersebut tidak perlu di "
                "station itu, misalnya torsi diabaikan (T_u ≤ 0.25 φT_cr) sehingga "
                "A_l dan A_t tidak dihitung.")
        figs = await _busy("Menggambar diagram...", _cached, res, name, build)
        zone_box.clear()
        with zone_box:
            _svg_tabs(figs or {}, ZONE_LABEL)

    async def _verify() -> None:
        prog = Progress()
        with cap_box:
            bar = progress_bar(prog)
        try:
            res.installed = await run.io_bound(verify_installed, res, forces, fcpe,
                                               progress=prog)
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Verifikasi gagal: {e}", type="negative", multi_line=True)
            return
        finally:
            bar.delete()
        _drop_cache(res, "cap_spag_installed", "cap_ratio_installed",
                    "cap_gov_installed", "force_table_installed")
        await _cap()
        _report()

    async def _cap() -> None:
        basis, kind = view["basis"], view["cap"]
        cap_box.clear()
        runs = res.runs
        if basis == "installed":
            if res.installed is None:
                with cap_box:
                    ui.label("Semua kombinasi akan dihitung ulang dengan tulangan "
                             "envelope (A_s maksimum per tanda momen, sengkang dan "
                             "A_t envelope).").classes("text-sm")
                    ui.button("Hitung ulang dengan tulangan envelope",
                              icon="published_with_changes", on_click=_verify) \
                        .props("unelevated color=primary")
                return
            runs = res.installed
            bad = int((runs.status != "OK").sum())
            with cap_box:
                ui.label(f"Verifikasi tulangan terpasang: {bad:,} dari {len(runs):,} "
                         "perhitungan tidak OK (tanpa pemeriksaan tata letak "
                         "resume).").classes("text-sm")
        build = {"governing": lambda: build_capacity_figures(runs),
                 "spaghetti": lambda: build_spaghetti_figures(runs, basis),
                 "ratio": lambda: build_ratio_figures(runs, basis)}[kind]
        name = {"governing": "cap_gov", "spaghetti": "cap_spag",
                "ratio": "cap_ratio"}[kind] + f"_{basis}"
        figs = await _busy("Menggambar plot...", _cached, res, name, build)
        with cap_box:
            ui.label(CAP_NOTES[kind]).classes("text-xs text-grey-7")
            names = dict(zip(figs or {}, ("Momen", "Geser", "Torsi")))
            _svg_tabs(figs or {}, names)
        _report()

    def _report() -> None:
        _report_section(report_box, res, forces, fcpe, H, _basis())

    ui.timer(0.05, _zone, once=True)
    ui.timer(0.10, _cap, once=True)


def _report_section(box, res, forces, fcpe, H: dict, basis: str) -> None:
    """Tabel gaya penentu, pilihan sampel, ZIP laporan PDF."""
    box.clear()
    crit = critical_cases(res)
    labels = {s.key: s.label for s in res.sections}
    runs = res.installed if basis == "installed" else res.runs
    table = _cached(res, f"force_table_{basis}",
                    lambda: section_force_table(res, runs))
    rows_by_key = {(int(r["Elem"]), str(r["Part"])): r
                   for r in table.to_dict("records")}
    sel: dict = {"rows": [], "extra": [], "criteria": list(CRITERIA),
                 "filter": "all", "more": {}}
    how = "tulangan terpasang" if basis == "installed" else "desain per kombinasi"

    with box:
        ui.label("Section kritis (penentu tiap bagian): " + "; ".join(
            f"{labels.get(k, k)} – {ld}" for k, ld in crit)).classes(
            "text-xs text-grey-7")
        ui.label(f"Gaya penentu per section (dasar tahanan: {how}). Kombinasi "
                 "pemberi M_u+ / M_u− / V_u / T_u terbesar dan rasio gaya/tahanan "
                 "sendiri terbesar (torsi yang boleh diabaikan = 0, "
                 f"{RATIO_CAP:g} = tahanan 0). Centang baris untuk menjadikannya "
                 "sampel.").classes("text-sm")
        with ui.row().classes("w-full items-center"):
            ui.toggle({"all": "Semua section", "bad": "Ada perhitungan tidak OK",
                       "crit": "Section kritis"}, value=sel["filter"],
                      on_change=lambda e: _set(sel, "filter", e.value, _filter)) \
                .props("dense no-caps")
            ui.space()
            ui.button("Tabel (CSV)", icon="download", on_click=lambda: save_bytes(
                table.to_csv(index=False).encode("utf-8-sig"),
                f"box_girder_gaya_penentu_{basis}.csv")).props("flat dense")
        ratio_rule = {"text-negative font-bold": "x > 1"}
        grid = _grid(table, height=320, rowSelection="multiple",
                     columnDefs=[{"field": c, "headerName": c,
                                  "minWidth": _width(c) + (30 if i == 0 else 0),
                                  "checkboxSelection": i == 0,
                                  "headerCheckboxSelection": i == 0,
                                  **({"cellClassRules": ratio_rule}
                                     if c.startswith("Rasio") else {})}
                                 for i, c in enumerate(table.columns)])

        def _filter():
            shown = table
            if sel["filter"] == "bad":
                shown = table[table["Tidak OK"] > 0]
            elif sel["filter"] == "crit":
                ck = {k for k, _ in crit}
                shown = table[[(int(r.Elem), str(r.Part)) in ck
                               for r in table.itertuples()]]
            grid.options["rowData"] = _records(shown)
            grid.update()

        async def _picked(_=None):
            rows = await grid.get_selected_rows()
            sel["rows"] = [(int(r["Elem"]), str(r["Part"])) for r in rows]
            _samples()

        grid.on("selectionChanged", _picked)
        kit.select(sel, "extra", {k: labels[k] for k in labels},
                   "Tambah section lain (cari manual)",
                   "Section yang tidak ada di tabel/terfilter; kriteria di bawah "
                   "dipakai untuk memilih kombinasinya.", multiple=True).props(
            "use-chips use-input").on_value_change(lambda: _samples())
        kit.select(sel, "criteria", {c: v[0] for c, v in CRITERIA.items()},
                   "Laporan untuk kriteria",
                   "Satu PDF per kombinasi; kriteria dengan kombinasi yang sama "
                   "digabung.", multiple=True).props("use-chips").on_value_change(
            lambda: _samples())
        more_box = ui.column().classes("w-full")
        sample_box = ui.column().classes("w-full")
        with ui.row().classes("w-full gap-2"):
            ui.button("ZIP PDF section kritis", icon="folder_zip",
                      on_click=lambda: _zip(crit, None, "box_girder_kritis.zip")) \
                .props("outline")
            zip_btn = ui.button("ZIP PDF sampel", icon="folder_zip",
                                on_click=lambda: _zip(*_sample_cases(),
                                                      "box_girder_sampel.zip")) \
                .props("unelevated color=primary")

    def _keys():
        return list(dict.fromkeys(sel["rows"] + [tuple(k) for k in sel["extra"]]))

    def _sample_list():
        out = []
        for k in _keys():
            row = rows_by_key.get(k)
            if row is not None:
                out += sample_cases(row, sel["criteria"])
            have = {ld for kk, ld, _ in out if kk == k}
            out += [(k, ld, "pilihan manual") for ld in sel["more"].get(k, [])
                    if ld not in have]
        return out

    def _sample_cases():
        lst = _sample_list()
        return [(k, ld) for k, ld, _ in lst], [why for _, _, why in lst]

    def _samples():
        keys = _keys()
        more_box.clear()
        if keys:
            with more_box, ui.expansion("Kombinasi tambahan per section "
                                        "(opsional)").classes("w-full"):
                for k in keys:
                    loads = sorted({f["load"] for f in forces.get(k, [])})
                    sel["more"].setdefault(k, [])
                    ui.select(loads, label=labels.get(k, str(k)), multiple=True,
                              on_change=lambda: _render_samples()).bind_value(
                        sel["more"], k).props("dense outlined use-chips").classes(
                        "w-full")
        _render_samples()

    def _render_samples():
        lst = _sample_list()
        sample_box.clear()
        zip_btn.set_enabled(bool(lst))
        if lst:
            with sample_box:
                _grid(pd.DataFrame([{"Section": labels.get(k, str(k)),
                                     "Kombinasi": ld, "Alasan": why}
                                    for k, ld, why in lst]),
                      height=min(80 + 32 * len(lst), 300))
                ui.label(f"{len(lst)} PDF akan dibuat untuk {len(_keys())} "
                         "section.").classes("text-xs text-grey-7")

    async def _zip(cases, reasons, filename):
        if not cases:
            ui.notify("Belum ada sampel.", type="warning")
            return
        prog = Progress()
        with box:
            bar = progress_bar(prog)
        try:
            out = await run.io_bound(reports_zip, cases, res, forces, fcpe,
                                     sheet_header(**H), progress=prog,
                                     reasons=reasons)
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Gagal membuat laporan: {e}", type="negative",
                      multi_line=True)
            return
        finally:
            bar.delete()
        await save_bytes(out[0], filename)

    _render_samples()
