"""
Aplikasi NiceGUI box girder: halaman Satu penampang dan Batch semua section.

Menjalankan:
    kft-calc ui box-girder                                   # jendela desktop
    uv run python -m kft_calc.modules.box_girder.ui --browser # tab browser

Perhitungan, gambar, dan laporan Typst ada di modul lain; file input `.json`
memakai key `in_*` yang sama dengan UI Streamlit lama. Tidak ada kalkulasi
rekayasa di sini.
"""

from __future__ import annotations

import argparse

from nicegui import run, ui

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.box_girder.context import build_report_context
from kft_calc.modules.box_girder.core import (
    BAR_DIAMETERS,
    AsMode,
    BarMode,
    MomentSign,
    SegmentType,
    ShearProcedure,
    calculate_box_girder,
    parse_tendon_text,
)
from kft_calc.modules.box_girder.defaults import (
    DEFAULT_TENDON_TEXT,
    FORCE_COMBO,
    SECTION_INFO,
)
from kft_calc.modules.box_girder.figures import (
    build_figures,
    fig_input_geometry,
    fig_input_tendon,
)
from kft_calc.modules.box_girder.ui_help import HELP
from kft_calc.modules.box_girder.ui_logic import (
    AL_RATIOS,
    BAR_GROUPS,
    ENUM_KEYS,
    MODULE_NAME,
    REPORT_TEMPLATE,
    TENDON_COLS,
    TORSION_GEO,
    _f,
    bars_label,
    build_input,
    default_state,
    geometry,
    header_info,
    tendon_rows,
    tendons_from_rows,
)
from kft_calc.shared import nicegui_kit as kit
from kft_calc.shared.nicegui_kit import metric, save_bytes, section, svg
from kft_calc.shared.renderer import render_report
from kft_calc.shared.ui_state import dump_inputs, file_stem, load_inputs

DEFAULT_PORT = 8502


# ─── isian ber-help (key help = nama variabel) ──────────────────────────────


def _num(S, key, label, step=None, fmt=None, help_key=None, minimum=None,
         maximum=None):
    return kit.num(S, key, label, step, fmt, HELP.get(help_key), minimum, maximum)


def _text(S, key, label, help_key=None):
    return kit.text(S, key, label, HELP.get(help_key))


def _check(S, key, label, help_key=None):
    return kit.check(S, key, label, HELP.get(help_key))


def _override(S, key_ovr, label_chk, key_val, label_val, step, fmt, help_chk,
              help_val):
    chk = _check(S, key_ovr, label_chk, help_chk)
    _num(S, key_val, label_val, step, fmt, help_val).bind_visibility_from(
        chk, "value")


def _kv_table(title: str, rows: dict) -> None:
    ui.label(title).classes("kc-title")
    ui.table(rows=[{"p": k, "v": v} for k, v in rows.items()], columns=[
        {"name": "p", "label": "Parameter", "field": "p", "align": "left"},
        {"name": "v", "label": "Nilai", "field": "v", "align": "right"},
    ], row_key="p").props("dense flat hide-header").classes("w-full")


def _as_design_card(d) -> None:
    with ui.card().classes("kc-card w-full"):
        ui.label("Desain A_s lentur (iterasi biseksi)").classes("kc-title")
        head = (f"M_r,perlu = {d.target:,.1f} kN·m · "
                f"M_r (A_s = 0) = {d.M_r0:,.1f} kN·m · ")
        if d.check_long:
            head += f"A_s,lentur = {d.A_s_req_flex:,.0f} mm² · "
        if d.D:
            head += (f"A_s,perlu = {d.A_s_req:,.0f} mm² (menentukan: {d.governs}) "
                     f"→ terpasang {d.n_bars} D{d.D:.0f} @ {d.spacing:.0f} mm = "
                     f"{d.A_s_prov:,.0f} mm²")
        else:
            head += "tendon saja sudah memenuhi, A_s lentur tidak perlu."
        ui.label(head).classes("text-sm")
        if not d.ok:
            ui.label(d.note).classes("text-sm text-warning")


def _detail_cards(out) -> None:
    f, t = out.flexure, out.torsion
    with ui.row().classes("w-full gap-4 no-wrap items-start"):
        with ui.card().classes("kc-card grow basis-0"):
            _kv_table("Lentur (metode pendekatan)", {
                "c": f"{f.c:.1f} mm", "a": f"{f.a:.1f} mm",
                "Perilaku": ("penampang persegi" if f.is_rectangular
                             else "penampang T"),
                "f_ps": f"{f.fps:.1f} MPa", "M_n": f"{f.M_n:,.1f} kN·m",
                "ε_t / φ": f"{f.eps_t:.5f} / {f.phi:.3f}",
                "M_r": f"{f.M_r:,.1f} kN·m",
                "M_cr": f"{out.min_reinf.M_cr:,.1f} kN·m"})
            sc = out.strain_compat
            ui.label(f"Kompatibilitas regangan: c = {sc.c:.1f} mm, M_r = "
                     f"{sc.M_r:,.1f} kN·m ({sc.n_iter} iterasi). Governing: "
                     f"{out.flexure_governing}." if sc is not None
                     else out.strain_compat_note).classes("text-xs text-grey-7")
        with ui.card().classes("kc-card grow basis-0"):
            if out.shear_general is not None:
                g = out.shear_general
                title = "Geser per web (5.7.3)"
                rows = {"d_v": f"{g.d_v:.1f} mm", "ε_s": f"{g.eps_s:.6f}",
                        "θ / β": f"{g.theta:.2f}° / {g.beta:.3f}",
                        "V_c": f"{g.V_c:,.1f} kN", "V_s": f"{g.V_s:,.1f} kN",
                        "φV_n": f"{g.phi_V_n:,.1f} kN", "s_max": f"{g.s_max:.0f} mm"}
            else:
                s = out.shear_segmental
                title = "Geser seluruh box (5.12.5.3.8)"
                rows = {"d": f"{s.d:.1f} mm", "K": f"{s.K:.3f}",
                        "V_u*": f"{s.V_u_star:,.1f} kN", "V_c": f"{s.V_c:,.1f} kN",
                        "V_s": f"{s.V_s:,.1f} kN", "φV_n": f"{s.phi_V_n:,.1f} kN",
                        "s_max": f"{s.s_max:.0f} mm"}
            rows["T_cr"] = f"{t.T_cr:,.1f} kN·m"
            if t.required:
                rows["A_t/s"] = f"{t.At_s_req:.4f} mm²/mm"
                rows["Kaki luar perlu/ada"] = f"{t.leg_req:.4f} / {t.leg_prov:.4f}"
                rows["A_l torsi"] = f"{t.A_l:,.0f} mm²"
            _kv_table(title, rows)


def build_single(actions) -> None:
    """Halaman satu penampang; tombol aksinya ditaruh di `actions` (header)."""
    S = default_state()
    rows = tendon_rows(parse_tendon_text(DEFAULT_TENDON_TEXT))
    cur: dict = {"inp": None, "out": None, "sig": None}

    # ── aksi ──
    async def compute():
        try:
            inp = build_input(S, rows)
        except Exception as e:  # noqa: BLE001 - pesan validasi pydantic
            ui.notify(f"Input tidak valid: {e}", type="negative", multi_line=True,
                      close_button="OK", timeout=0)
            return
        note = ui.notification("Menghitung...", spinner=True, timeout=None)
        try:
            out = await run.io_bound(calculate_box_girder, inp)
            figs = await run.io_bound(build_figures, inp, out)
        except Exception as e:  # noqa: BLE001
            note.dismiss()
            ui.notify(f"Perhitungan gagal: {e}", type="negative", multi_line=True)
            return
        note.dismiss()
        cur.update(inp=inp, out=out)
        show_result(inp, out, figs)
        report_btn.enable()
        ui.notify("Selesai: " + ("semua OK" if out.status == "OK" else "ada NOT OK"),
                  type="positive" if out.status == "OK" else "warning")

    async def report():
        if cur["out"] is None:
            ui.notify("Hitung dulu.", type="warning")
            return
        fmt = OutputFormat(S["in_output_format"])
        ctx = build_report_context(cur["inp"], cur["out"], header_info(S),
                                   S["in_element_id"])
        note = ui.notification("Menyusun laporan...", spinner=True, timeout=None)
        try:
            data = await run.io_bound(render_report, REPORT_TEMPLATE, ctx, fmt)
        except Exception as e:  # noqa: BLE001
            note.dismiss()
            ui.notify(f"Gagal membuat laporan: {e}. Coba format Typst (.typ) "
                      "lalu kompilasi manual.", type="negative", multi_line=True,
                      close_button="OK", timeout=0)
            return
        note.dismiss()
        await save_bytes(data, build_output_filename(
            MODULE_NAME, S["in_element_id"], fmt))

    async def save():
        data = dump_inputs(S, MODULE_NAME, {"tendons": rows})
        stem = file_stem(MODULE_NAME, S["in_project"], S["in_element_id"])
        await save_bytes(data, f"{stem}.json")

    async def on_upload(e):
        raw = await e.file.read()
        try:
            values, extra, notes = load_inputs(raw, MODULE_NAME, ENUM_KEYS)
        except ValueError as err:
            ui.notify(str(err), type="negative", multi_line=True)
            return
        base = default_state()
        unknown = [k for k in values if k not in base]
        for k, v in values.items():
            if k in base:
                S[k] = float(v) if isinstance(base[k], float) and isinstance(
                    v, int) and not isinstance(v, bool) else v
        if extra.get("tendons") is not None:
            rows[:] = [{c: r.get(c) for c in TENDON_COLS} for r in extra["tendons"]]
            refresh_grid()
        open_dlg.close()
        msg = f"Input dimuat ({len(values)} nilai)."
        if notes or unknown:
            msg += f" {len(notes) + len(unknown)} diabaikan."
        ui.notify(msg, type="positive")

    # ── tombol aksi di header ──
    with actions:
        ui.button("Buka", icon="folder_open", on_click=lambda: open_dlg.open()) \
            .props("flat color=white").tooltip(HELP["io_load"])
        ui.button("Simpan", icon="save", on_click=save) \
            .props("flat color=white").tooltip(HELP["io_save"])
        ui.separator().props("vertical dark").classes("mx-1")
        ui.button("Hitung", icon="calculate", on_click=compute) \
            .props("unelevated color=accent text-color=black")
        report_btn = ui.button("Laporan", icon="picture_as_pdf", on_click=report) \
            .props("unelevated color=white text-color=secondary") \
            .tooltip("Laporan PDF/Typst; format dipilih di tab Laporan")
        report_btn.disable()

    with ui.dialog() as open_dlg, ui.card().classes("w-96"):
        ui.label("Buka file input (.json)").classes("text-base font-semibold")
        ui.label("File simpanan kft-calc box girder (termasuk versi lama).").classes(
            "text-xs text-grey-7")
        ui.upload(on_upload=on_upload, auto_upload=True).props(
            "accept=.json flat bordered").classes("w-full").mark(
            "open-json").tooltip(HELP["io_load"])

    # ── isi: input (kiri) | pratinjau & hasil (kanan) ──
    with ui.splitter(value=42, limits=(30, 60)).classes("w-full").style(
            "height: calc(100vh - 64px)") as split:
        with split.before:
            with ui.row().classes("w-full h-full no-wrap gap-0"):
                with ui.tabs().props("vertical dense active-color=primary "
                                     "indicator-color=primary").classes(
                        "w-32 h-full border-r") as tabs:
                    t_opt = ui.tab("opt", "Opsi", "tune")
                    t_mat = ui.tab("mat", "Material", "science")
                    t_geo = ui.tab("geo", "Geometri", "straighten")
                    t_tdn = ui.tab("tdn", "Tendon", "linear_scale")
                    t_reb = ui.tab("reb", "Tulangan", "grid_on")
                    t_frc = ui.tab("frc", "Gaya", "south")
                    t_rep = ui.tab("rep", "Laporan", "description")
                with ui.tab_panels(tabs, value=t_geo).props(
                        "vertical transition-duration=0").classes(
                        "grow h-full bg-transparent"):
                    with ui.tab_panel(t_opt).classes("gap-2"):
                        section("Opsi perhitungan")
                        ui.select({MomentSign.NEGATIVE: "Negatif (pelat bawah "
                                   "tertekan)", MomentSign.POSITIVE: "Positif (flens "
                                   "atas tertekan)"}, label="Tanda momen") \
                            .bind_value(S, "in_moment_sign").props(
                            "dense outlined").classes("w-full").tooltip(
                            HELP["moment_sign"])
                        ui.select({SegmentType.NON_SEGMENTAL: "Non-segmental (cor "
                                   "di tempat)", SegmentType.SEGMENTAL_CIP:
                                   "Segmental cor di tempat",
                                   SegmentType.SEGMENTAL_PRECAST:
                                   "Segmental pracetak"}, label="Jenis konstruksi") \
                            .bind_value(S, "in_segment_type").props(
                            "dense outlined").classes("w-full").tooltip(
                            HELP["segment_type"])
                        ui.select({ShearProcedure.GENERAL: "5.7.3 Prosedur Umum",
                                   ShearProcedure.SEGMENTAL: "5.12.5.3.8 segmental"},
                                  label="Prosedur geser/torsi") \
                            .bind_value(S, "in_shear_procedure").props(
                            "dense outlined").classes("w-full").tooltip(
                            HELP["shear_procedure"] + " Non-segmental selalu "
                            "memakai 5.7.3.")
                        section("Faktor tahanan (5.5.4.2)")
                        _num(S, "in_phi_flexure_max", "φ lentur maksimum", 0.05,
                             "%.2f", "phi_flexure_max", 0.75, 1.0)
                        _num(S, "in_phi_v", "φ_v geser dan torsi", 0.05, "%.2f",
                             "phi_v", 0.01, 1.0)
                        _num(S, "in_phi_c", "φ_c aksial (5.7.3.5-1)", 0.05, "%.2f",
                             "phi_c", 0.01, 1.0)
                    with ui.tab_panel(t_mat):
                        section("Beton")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _num(S, "in_fc", "f'c (MPa)", 5.0, None, "fc", 1.0)
                            _num(S, "in_lam", "λ beton ringan", 0.05, "%.2f", "lam")
                            _num(S, "in_wc", "w_c (kg/m³)", 50.0, None, "wc")
                        section("Prategang")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _num(S, "in_fpu", "f_pu (MPa)", 10.0, None, "fpu")
                            _num(S, "in_fpy_ratio", "f_py / f_pu", 0.01, "%.2f",
                                 "fpy_ratio")
                            _num(S, "in_fpe", "f_pe global (MPa)", 10.0, None, "fpe")
                            _num(S, "in_Ep", "E_p (MPa)", 1000.0, None, "Ep")
                        section("Tulangan")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _num(S, "in_fy", "f_y (MPa)", 10.0, None, "fy")
                            _num(S, "in_Es", "E_s (MPa)", 1000.0, None, "Es")
                    with ui.tab_panel(t_geo):
                        section("Dimensi box (mm)")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _num(S, "in_h", "h - tinggi box", 50.0, "%.1f", "h")
                            _num(S, "in_t_web", "t_web - tebal 1 web", 10.0, None,
                                 "t_web")
                            _num(S, "in_b_top", "b_atas - lebar pelat atas", 100.0,
                                 None, "b_top")
                            _num(S, "in_t_top", "t_atas - tebal pelat atas", 10.0,
                                 "%.1f", "t_top")
                            _num(S, "in_b_bot", "b_bawah - lebar pelat bawah",
                                 100.0, None, "b_bot")
                            _num(S, "in_t_bot", "t_bawah - tebal pelat bawah", 10.0,
                                 "%.1f", "t_bot")
                            _num(S, "in_d_duct", "Diameter duct web", 5.0, None,
                                 "d_duct")
                        _check(S, "in_duct_grouted", "Duct grouted", "duct_grouted")
                        cant = _check(S, "in_use_b_cant", "Web miring - input b_kant",
                                      "use_b_cant")
                        _num(S, "in_b_cant", "b_kant - kantilever tiap sisi (mm)",
                             50.0, None, "b_cant").bind_visibility_from(cant, "value")
                        section("Properti penampang (dari model)")
                        _override(S, "in_ovr_A_g", "Input manual A_g", "in_val_A_g",
                                  "A_g (mm²)", 10000.0, "%.0f", "ovr_A_g", "A_g")
                        _override(S, "in_ovr_I_g", "Input manual I_g", "in_val_I_g",
                                  "I_g (mm⁴)", 1e10, "%.4e", "ovr_I_g", "I_g")
                        sc = _check(S, "in_ovr_Sc", "Input manual Sc (menentukan y_t)",
                                    "ovr_Sc")
                        _num(S, "in_val_Stop", "Sc_top (mm³)", 1e8, "%.4e",
                             "S_top").bind_visibility_from(sc, "value")
                        _num(S, "in_val_Sbot", "Sc_bottom (mm³, bila I_g tidak "
                             "diinput)", 1e8, "%.4e", "S_bot").bind_visibility_from(
                            sc, "value")
                        with ui.column().classes("w-full gap-1").bind_visibility_from(
                                sc, "value", backward=lambda v: not v):
                            _override(S, "in_ovr_y_t", "Input manual y_t",
                                      "in_val_y_t", "y_t (mm)", 10.0, "%.1f",
                                      "ovr_y_t", "y_t")
                        _override(S, "in_ovr_f_cpe", "Input manual f_cpe",
                                  "in_val_f_cpe", "f_cpe (MPa)", 0.1, "%.4f",
                                  "ovr_f_cpe", "f_cpe")
                        section("Geometri torsi (dari model)")
                        for key, label, step in TORSION_GEO:
                            _override(S, f"in_ovr_{key}", f"Input manual {key}",
                                      f"in_val_{key}", label, step, "%.4g",
                                      f"ovr_{key}", key)
                    with ui.tab_panel(t_tdn):
                        section("Tabel tendon (y_p dari serat atas, x_p dari "
                                 "centerline)")
                        grid = ui.aggrid({
                            "columnDefs": [
                                {"field": "ID", "editable": True, "minWidth": 95,
                                 "flex": 1, "checkboxSelection": True},
                                *({"field": c, "editable": True, "flex": 1,
                                   "minWidth": 70, "type": "numericColumn",
                                   "headerTooltip": {"A_ps": "mm²", "y_p": "mm",
                                                     "x_p": "mm",
                                                     "f_pe": "MPa"}[c]}
                                  for c in TENDON_COLS[1:]),
                            ],
                            "rowData": rows,
                            "rowSelection": "multiple",
                            "stopEditingWhenCellsLoseFocus": True,
                        }, theme="quartz").classes("w-full").style("height: 340px")

                        def refresh_grid():
                            grid.options["rowData"] = rows
                            grid.update()

                        def cell_changed(e):
                            i = e.args.get("rowIndex")
                            if i is not None and 0 <= i < len(rows):
                                d = e.args.get("data") or {}
                                rows[i] = {c: d.get(c) for c in TENDON_COLS}

                        grid.on("cellValueChanged", cell_changed)

                        async def delete_selected():
                            sel = await grid.get_selected_rows()
                            ids = {(r.get("ID"), _f(r.get("A_ps")), _f(r.get("y_p")))
                                   for r in sel}
                            rows[:] = [r for r in rows if (r.get("ID"), _f(r.get(
                                "A_ps")), _f(r.get("y_p"))) not in ids]
                            refresh_grid()

                        with ui.row().classes("gap-2"):
                            ui.button("Tambah", icon="add", on_click=lambda: (
                                rows.append({"ID": f"T{len(rows) + 1}", "A_ps": 0.0,
                                             "y_p": 0.0, "x_p": None,
                                             "f_pe": None}), refresh_grid())) \
                                .props("outline dense")
                            ui.button("Hapus terpilih", icon="delete",
                                      on_click=delete_selected).props("outline dense")
                        tdn_info = ui.label().classes("text-sm text-grey-8")
                        section("Tempel data tendon")
                        ui.textarea(placeholder="Aps T1 4900 / yp T1 350 ... atau "
                                    "ID A_ps y_p [x_p [f_pe]]").bind_value(
                            S, "in_tendon_text").props("outlined autogrow").classes(
                            "w-full").tooltip(HELP["tendon_text"])

                        def apply_text():
                            try:
                                rows[:] = tendon_rows(parse_tendon_text(
                                    S["in_tendon_text"]))
                            except ValueError as err:
                                ui.notify(f"Data tendon tidak valid: {err}",
                                          type="negative")
                                return
                            refresh_grid()
                            ui.notify(f"{len(rows)} tendon diterapkan.",
                                      type="positive")

                        ui.button("Terapkan ke tabel", icon="playlist_add_check",
                                  on_click=apply_text).props("outline dense")
                    with ui.tab_panel(t_reb):
                        section("Tulangan sisi tarik")
                        ui.toggle({AsMode.DESIGN: "Desain A_s", AsMode.GIVEN:
                                   "Input A_s"}).bind_value(S, "in_As_mode").props(
                            "dense no-caps").tooltip(HELP["As_mode"])
                        _num(S, "in_A_s", "A_s (mm²)", 500.0, None, "A_s") \
                            .bind_visibility_from(S, "in_As_mode",
                                                  backward=lambda v: v == AsMode.GIVEN)
                        _num(S, "in_d_s", "d_s - dari serat tekan (mm)", 5.0, None,
                             "d_s")
                        section("Mode penulangan")
                        ui.toggle({BarMode.SPACING: "Spasi → D",
                                   BarMode.DIAMETER: "D → spasi",
                                   BarMode.CHECK: "Cek"}).bind_value(
                            S, "in_bar_mode").props("dense no-caps").tooltip(
                            HELP["bar_mode"])
                        with ui.grid(columns=3).classes("w-full gap-2"):
                            _num(S, "in_cover", "Selimut (mm)", 5.0, None, "cover")
                            _num(S, "in_n_legs", "Kaki sengkang min", 1, "%.0f",
                                 "n_legs", 2, 12)
                            _num(S, "in_n_legs_max", "Kaki maks", 1, "%.0f",
                                 "n_legs_max", 2, 12)
                        section("Tulangan per kelompok")
                        for ks, kd, label in BAR_GROUPS:
                            ui.label(label).classes("text-sm font-medium mt-1")
                            with ui.row().classes("w-full no-wrap gap-2"):
                                _num(S, f"in_{ks}", "s (mm)", 25.0, None, "bar_s",
                                     50.0, 450.0 if ks == "s_web_bar" else 1000.0) \
                                    .bind_visibility_from(
                                        S, "in_bar_mode",
                                        backward=lambda v: v != BarMode.DIAMETER)
                                ui.select({d: f"D{d:.0f}" for d in BAR_DIAMETERS},
                                          label="D").bind_value(S, f"in_{kd}") \
                                    .props("dense outlined").classes("w-full") \
                                    .tooltip(HELP["bar_D"]) \
                                    .bind_visibility_from(
                                        S, "in_bar_mode",
                                        backward=lambda v: v != BarMode.SPACING)
                        with ui.expansion("Proporsi tulangan (opsional)",
                                          icon="pie_chart").classes("w-full"):
                            al = _check(S, "in_ovr_al", "Proporsi A_l torsi manual",
                                        "ovr_al")
                            with ui.grid(columns=2).classes("w-full gap-2") \
                                    .bind_visibility_from(al, "value"):
                                for k, label in AL_RATIOS:
                                    _num(S, f"in_{k}", label, 0.01, "%.3f",
                                         "al_ratio", 0.0, 1.0)
                            _override(S, "in_ovr_as", "Porsi A_s kantilever manual",
                                      "in_As_ratio_cantilever", "Porsi A_s di "
                                      "kantilever", 0.05, "%.3f", "ovr_as",
                                      "As_ratio_cantilever")
                    with ui.tab_panel(t_frc):
                        section("Gaya terfaktor bersamaan (seluruh box)")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _num(S, "in_M_u", "|M_u| (kN·m)", 1000.0, None, "M_u",
                                 0.0)
                            _num(S, "in_V_u", "V_u (kN)", 100.0, None, "V_u", 0.0)
                            _num(S, "in_T_u", "T_u (kN·m)", 100.0, None, "T_u", 0.0)
                            _num(S, "in_V_p", "V_p (kN)", 100.0, None, "V_p", 0.0)
                            _num(S, "in_N_u", "N_u, tarik + (kN)", 100.0, None, "N_u")
                        ui.label(f"Bawaan: kombinasi {FORCE_COMBO} di Station "
                                 f"{SECTION_INFO['station']}; V_p = 0.").classes(
                            "text-xs text-grey-7")
                    with ui.tab_panel(t_rep):
                        section("Identitas penampang")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _text(S, "in_station", "Station", "station")
                            _text(S, "in_elem", "Elem", "elem")
                            _text(S, "in_part", "Part", "part")
                            _text(S, "in_element_id", "ID elemen (nama file)",
                                  "element_id")
                        section("Kop laporan")
                        with ui.grid(columns=2).classes("w-full gap-2"):
                            _text(S, "in_client", "Klien", "client")
                            _text(S, "in_project", "Proyek", "project")
                            _text(S, "in_project_number", "No. proyek",
                                  "project_number")
                            _text(S, "in_job", "No. pekerjaan", "job")
                            _text(S, "in_version", "Versi", "version")
                            _text(S, "in_engineer", "Engineer", "engineer")
                            _text(S, "in_checked_by", "Checked by", "checked_by")
                            _text(S, "in_reviewer", "Reviewer", "reviewer")
                        ui.toggle({OutputFormat.PDF: "PDF", OutputFormat.TYP:
                                   "Typst (.typ)"}).bind_value(
                            S, "in_output_format").props("dense no-caps")

        with split.after:
            with ui.column().classes("w-full h-full overflow-auto p-4 gap-4"):
                with ui.card().classes("kc-card w-full"):
                    with ui.row().classes("w-full items-center"):
                        ui.label("Pratinjau penampang").classes(
                            "text-base font-semibold")
                        ui.space()
                        view = ui.toggle({"geo": "Dimensi", "tdn": "Tendon"},
                                         value="geo").props("dense no-caps")
                    preview = ui.html("", sanitize=False).classes("kc-svg w-full")
                result_box = ui.column().classes("w-full gap-4")
                with result_box:
                    with ui.card().classes("kc-card w-full items-center p-8"):
                        ui.icon("calculate", size="40px").classes("text-grey-5")
                        ui.label("Isi input di kiri, lalu klik Hitung.").classes(
                            "text-grey-7")

    # ── pratinjau hidup (hanya digambar ulang bila input berubah) ──
    def refresh_preview():
        tendons = tendons_from_rows(rows)
        sig = (view.value, tuple(geometry(S).items()),
               tuple((t.A_ps, t.y_p, t.x_p) for t in tendons))
        if sig == cur["sig"]:
            return
        cur["sig"] = sig
        try:
            svg = (fig_input_geometry(geometry(S)) if view.value == "geo"
                   else fig_input_tendon(geometry(S), tendons))
            preview.set_content(svg)
        except Exception as e:  # noqa: BLE001 - input sementara belum konsisten
            preview.set_content(f"<div class='text-negative text-sm'>Gambar belum "
                                f"bisa dibuat: {e}</div>")
        if tendons:
            a = sum(t.A_ps for t in tendons)
            yc = sum(t.A_ps * t.y_p for t in tendons) / a
            tdn_info.set_text(f"{len(tendons)} tendon · A_ps {a:,.0f} mm² · "
                              f"y_p,c {yc:.1f} mm")
        else:
            tdn_info.set_text("Belum ada tendon valid.")

    ui.timer(0.4, refresh_preview)

    def show_result(inp, out, figs):
        result_box.clear()
        flex = inp.M_u / out.M_r_governing if out.M_r_governing else 0.0
        sh = out.shear_general or out.shear_segmental
        sh_name = "Geser per web" if out.shear_general else "Geser box"
        max_r = max(c.ratio for c in out.checks)
        with result_box:
            with ui.row().classes("w-full gap-3 no-wrap"):
                metric("Lentur M_u / M_r", f"{flex:.3f}", flex <= 1.0,
                        out.flexure_governing)
                metric(sh_name, f"{sh.ratio:.3f}", sh.ratio <= 1.0)
                metric("Torsi", "Diperhitungkan" if out.torsion.required
                        else "Diabaikan", None,
                        f"0.25 φT_cr = {out.torsion.T_lim:,.0f} kN·m")
                metric("Status", "OK" if out.status == "OK" else "NOT OK",
                        out.status == "OK", f"rasio maks {max_r:.3f}")
            with ui.card().classes("kc-card w-full"):
                ui.label("Rekapitulasi pemeriksaan").classes("text-base font-semibold")
                tbl = ui.table(rows=[
                    {"i": i, "name": c.name, "clause": c.clause, "unit": c.unit,
                     "demand": f"{c.demand:,.2f}", "capacity": f"{c.capacity:,.2f}",
                     "ratio": f"{c.ratio:.3f}", "status": c.status}
                    for i, c in enumerate(out.checks)], columns=[
                    {"name": "name", "label": "Pemeriksaan", "field": "name",
                     "align": "left"},
                    {"name": "clause", "label": "Pasal", "field": "clause",
                     "align": "left"},
                    {"name": "demand", "label": "Kebutuhan", "field": "demand"},
                    {"name": "capacity", "label": "Kapasitas", "field": "capacity"},
                    {"name": "unit", "label": "Satuan", "field": "unit"},
                    {"name": "ratio", "label": "Rasio", "field": "ratio"},
                    {"name": "status", "label": "Status", "field": "status"},
                ], row_key="i").props("dense flat wrap-cells").classes("w-full")
                tbl.add_slot("body-cell-status", """
                    <q-td :props="props">
                      <q-badge :color="props.value == 'OK' ? 'positive' : 'negative'"
                               :label="props.value" />
                    </q-td>""")
            if out.as_design is not None:
                _as_design_card(out.as_design)
            if out.schedule:
                with ui.card().classes("kc-card w-full"):
                    ui.label("Resume tulangan").classes("text-base font-semibold")
                    ui.table(rows=[
                        {"i": i, "loc": r.location, "req": f"{r.A_req:,.0f}",
                         "len": f"{r.length:.0f}" if r.length else "-",
                         "bars": bars_label(r), "prov": f"{r.A_prov:,.0f}",
                         "status": r.status}
                        for i, r in enumerate(out.schedule)], columns=[
                        {"name": "loc", "label": "Lokasi", "field": "loc",
                         "align": "left"},
                        {"name": "len", "label": "ℓ (mm)", "field": "len"},
                        {"name": "req", "label": "Perlu (mm²)", "field": "req"},
                        {"name": "bars", "label": "Penulangan", "field": "bars"},
                        {"name": "prov", "label": "Terpasang (mm²)", "field": "prov"},
                        {"name": "status", "label": "Status", "field": "status"},
                    ], row_key="i").props("dense flat").classes("w-full")
            _detail_cards(out)
            with ui.card().classes("kc-card w-full"):
                names = {"section": "Penampang", "flexure": "Lentur",
                         "strain": "Regangan", "shear": "Geser", "torsion": "Torsi",
                         "rebar": "Penulangan"}
                with ui.tabs().props("dense align=left no-caps") as ftabs:
                    ft = {k: ui.tab(k, v) for k, v in names.items()}
                with ui.tab_panels(ftabs, value=ft["section"]).props(
                        "transition-duration=0").classes("w-full"):
                    for k in names:
                        with ui.tab_panel(ft[k]):
                            if figs.get(k):
                                svg(figs[k])
                            else:
                                ui.label(out.strain_compat_note).classes(
                                    "text-grey-7")


# ─── aplikasi ───────────────────────────────────────────────────────────────


def build_app() -> None:
    """Kerangka aplikasi: header, pilihan halaman, dua halaman."""
    from kft_calc.modules.box_girder.batch_ui import build_batch

    kit.setup_theme()
    dark = ui.dark_mode()
    with ui.header(elevated=True).classes(
            "items-center gap-3 px-5 py-1 bg-secondary"):
        ui.icon("architecture", size="28px").classes("text-accent")
        with ui.column().classes("gap-0"):
            ui.label("kft-calc  ·  Box Girder").classes("text-lg font-semibold")
            ui.label("Kapasitas penampang prategang · AASHTO LRFD 2020 · "
                     "Strength").classes("text-xs opacity-70")
        with ui.tabs(value="single").props("dense no-caps indicator-color=accent "
                             "active-color=white").classes("ml-6") as pages:
            p_single = ui.tab("single", "Satu penampang", "crop_square")
            p_batch = ui.tab("batch", "Batch semua section", "view_week")
        ui.space()
        single_actions = ui.row().classes("items-center gap-1").bind_visibility_from(
            pages, "value", backward=lambda v: v in ("single", p_single))
        ui.button(icon="dark_mode", on_click=dark.toggle) \
            .props("flat round color=white").tooltip("Tema gelap / terang")
    with ui.tab_panels(pages, value="single").props(
            "transition-duration=0").classes("w-full bg-transparent p-0"):
        with ui.tab_panel(p_single).classes("p-0"):
            build_single(single_actions)
        with ui.tab_panel(p_batch).classes("p-0"):
            build_batch()


def run_app(native: bool = True, port: int = DEFAULT_PORT, show: bool = True) -> None:
    ui.run(build_app, title="kft-calc · Box Girder", favicon="🌉", port=port,
           native=native, window_size=(1500, 950) if native else None,
           reload=False, show=show and not native, show_welcome_message=False,
           language="id", reconnect_timeout=30)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="kft-calc box girder (NiceGUI)")
    p.add_argument("--browser", action="store_true",
                   help="buka di tab browser, bukan jendela desktop")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--no-show", action="store_true",
                   help="mode browser: jangan buka browser otomatis")
    a = p.parse_args(argv)
    run_app(native=not a.browser, port=a.port, show=not a.no_show)


def run_ui() -> None:
    """Entry point skrip `box-girder-ui` (sama dengan `kft-calc ui box-girder`)."""
    main()


if __name__ in {"__main__", "__mp_main__"}:
    main()
