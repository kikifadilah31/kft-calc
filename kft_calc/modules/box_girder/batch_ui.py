"""
Halaman Streamlit batch: desain tulangan semua section x kombinasi dari 3 CSV.

Dipanggil dari ui.py (pilihan halaman "Batch semua section").
"""

from __future__ import annotations

import io

import pandas as pd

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
    SHEET_DEFAULTS,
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

KEY = "box_girder_batch"

# Cache gambar matplotlib per hasil batch (dibuang saat batch baru dijalankan)
_CACHE: dict = {}


def _cached(res, name: str, build):
    key = (id(res), name)
    if key not in _CACHE:
        _CACHE[key] = build()
    return _CACHE[key]


def _read_csv(upload) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(upload.getvalue()), encoding="utf-8-sig")


def _settings_form(st) -> BatchSettings:
    """Input pengaturan batch (material, faktor, mode tulangan)."""
    with st.expander("Pengaturan batch", expanded=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("**Material**")
            fc = st.number_input("f'c (MPa)", 1.0, 103.0, 50.0, 5.0, key="b_fc",
                                 help=HELP["fc"])
            fy = st.number_input("f_y (MPa)", 1.0, 700.0, 420.0, 10.0, key="b_fy",
                                 help=HELP["fy"])
            fpu = st.number_input("f_pu (MPa)", 1.0, 2500.0, 1860.0, 10.0,
                                  key="b_fpu", help=HELP["fpu"])
            fpe = st.number_input("f_pe cadangan (tendon tanpa fpe) (MPa)", 1.0,
                                  2000.0, 1100.0, 10.0, key="b_fpe", help=HELP["b_fpe"])
            low_fpe = st.selectbox(
                "Tendon dengan f_pe < 0.5 f_pu", list(LOW_FPE_POLICIES),
                format_func=LOW_FPE_POLICIES.get, key="b_lowfpe", help=HELP["b_lowfpe"])
        with c2:
            st.markdown("**Faktor & prosedur**")
            phi_flex = st.number_input("phi lentur maks", 0.75, 1.0, 1.0, 0.05,
                                       key="b_phif", help=HELP["phi_flexure_max"])
            phi_v = st.number_input("phi_v", 0.01, 1.0, 0.90, 0.05, key="b_phiv",
                                    help=HELP["phi_v"])
            phi_c = st.number_input("phi_c", 0.01, 1.0, 0.75, 0.05, key="b_phic",
                                    help=HELP["phi_c"])
            seg = st.selectbox("Jenis konstruksi", list(SegmentType),
                               format_func=lambda x: x.value, key="b_seg",
                                   help=HELP["segment_type"])
            procs = [ShearProcedure.GENERAL]
            if seg != SegmentType.NON_SEGMENTAL:
                procs.append(ShearProcedure.SEGMENTAL)
            proc = st.selectbox("Prosedur geser/torsi", procs,
                                format_func=lambda x: x.value, key="b_proc",
                                    help=HELP["shear_procedure"])
        with c3:
            st.markdown("**Penempatan**")
            ds_off = st.number_input("d_s = H - offset; offset (mm)", 10.0, 500.0,
                                     100.0, 5.0, key="b_dsoff", help=HELP["b_dsoff"])
            cover = st.number_input("Selimut ke sengkang (mm)", 10.0, 150.0, 50.0,
                                    5.0, key="b_cover", help=HELP["b_cover"])
            d_duct = st.number_input("Diameter duct web (mm)", 0.0, 300.0, 100.0,
                                     5.0, key="b_duct", help=HELP["d_duct"])
            n_legs = int(st.number_input("Kaki sengkang per web (min)", 2, 12, 2, 1,
                                         key="b_nlegs", help=HELP["n_legs"]))
            n_legs_max = int(st.number_input(
                "Maks kaki per web (desain otomatis)", 2, 12, 6, 1, key="b_nlegsmax",
                help=HELP["n_legs_max"]))
            grouted = st.checkbox("Duct grouted", True, key="b_grout",
                                  help=HELP["duct_grouted"])

        st.markdown("**Mode penulangan (desain)**")
        mode = st.radio(
            "Mode", [BarMode.SPACING, BarMode.DIAMETER], horizontal=True,
            format_func=lambda x: {
                BarMode.SPACING: "Input spasi → output diameter",
                BarMode.DIAMETER: "Input diameter → output spasi (bulat 50 mm)",
            }[x], key="b_mode", label_visibility="collapsed", help=HELP["b_mode"])
        cols = st.columns(4)
        bars = {}
        for col, (ks, kd, lab, s0, d0) in zip(cols, (
            ("s_slab_bar", "D_slab_bar", "Pelat", 100.0, 32.0),
            ("s_web_bar", "D_web_bar", "Web A_l", 100.0, 22.0),
            ("s", "d_stirrup", "Sengkang", 100.0, 19.0),
            ("s_at", "D_at", "A_t pelat", 100.0, 16.0),
        )):
            if mode == BarMode.SPACING:
                bars[ks] = col.number_input(
                    f"s {lab} (mm)", 50.0, 450.0 if ks == "s_web_bar" else 1000.0,
                    s0, 25.0, key=f"b_{ks}", help=HELP["bar_s"])
            else:
                bars[kd] = col.selectbox(
                    f"D {lab}", list(BAR_DIAMETERS),
                    index=list(BAR_DIAMETERS).index(d0),
                    format_func=lambda d: f"D{d:.0f}", key=f"b_{kd}",
                        help=HELP["bar_D"])
    return BatchSettings(
        fc=fc, fy=fy, fpu=fpu, fpe=fpe, phi_flexure_max=phi_flex, phi_v=phi_v,
        phi_c=phi_c, segment_type=seg, shear_procedure=proc, bar_mode=mode,
        d_s_offset=ds_off, cover=cover, d_duct=d_duct, duct_grouted=grouted,
        low_fpe=low_fpe, n_legs=n_legs, n_legs_max=max(n_legs_max, n_legs), **bars,
    )


def render(st) -> None:
    """Halaman batch."""
    st.subheader("📦 Batch desain tulangan semua section")
    st.caption(
        "Upload tiga CSV dari model. Setiap section (I dan J) dihitung untuk semua "
        "kombinasi dalam mode desain; tiap bagian tulangan diambil envelope-nya. "
        "Konvensi: My+ = momen positif, Axial tarik +, V_p = 0, f_cpe = rata-rata "
        "Sig-xx PR di serat tarik (tarik → 0)."
    )
    u1, u2, u3 = st.columns(3)
    f_prop = u1.file_uploader("Design properties (CSV)", type="csv", key="b_up1",
                              help=HELP["up_props"])
    f_force = u2.file_uploader("Gaya ultimate (CSV)", type="csv", key="b_up2",
                               help=HELP["up_forces"])
    f_sig = u3.file_uploader("Tegangan PR / f_cpe (CSV)", type="csv", key="b_up3",
                             help=HELP["up_sig"])
    with st.expander("Notasi kolom CSV design properties"):
        st.image(fig_input_geometry(
            {"h": 3000.0, "b_top": 11200.0, "t_top": 400.0, "b_bot": 6300.0,
             "t_bot": 400.0, "t_web": 600.0, "d_duct": 100.0}, csv_names=True),
            width="stretch")
        st.caption("Kolom tendon per ID: 'Aps <ID>' (mm2), 'yp <ID>' dari serat "
                   "atas, 'xp <ID>' dari centerline (kiri negatif), 'fpe <ID>' "
                   "(MPa). Lihat tab Tendon di halaman Satu penampang untuk "
                   "gambar asal pengukuran.")
    settings = _settings_form(st)

    if not (f_prop and f_force and f_sig):
        st.info("Upload ketiga file CSV untuk menjalankan batch.")
        data = st.session_state.get(KEY)
        if data:  # hasil batch sebelumnya tetap ditampilkan
            _show_results(st, data["res"], data["forces"], data["fcpe"])
        return
    try:
        sections = read_properties(_read_csv(f_prop))
        forces = read_forces(_read_csv(f_force))
        fcpe = read_fcpe(_read_csv(f_sig), settings.fcpe_load)
    except Exception as e:  # noqa: BLE001
        st.error(f"❌ Gagal membaca CSV: {e}")
        return
    loads = sorted({f["load"] for fl in forces.values() for f in fl})
    n_rc = sum(1 for s in sections if not s.tendons)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Section", len(sections))
    m2.metric("Kombinasi", len(loads))
    m3.metric("Perhitungan", sum(len(forces.get(s.key, [])) for s in sections))
    m4.metric("Tanpa tendon (beton bertulang)", n_rc)

    if st.button("▶️ Jalankan batch", type="primary", width="stretch"):
        bar = st.progress(0.0, text="Menghitung...")

        def prog(i, n, label):
            bar.progress(i / n, text=f"{i}/{n}  {label}")

        res = run_batch(sections, forces, fcpe, settings, progress=prog)
        bar.empty()
        st.session_state[KEY] = {"res": res, "forces": forces, "fcpe": fcpe}
        _CACHE.clear()
        _clear_outputs(st)

    data = st.session_state.get(KEY)
    if not data:
        return
    res = data["res"]
    _show_results(st, res, data["forces"], data["fcpe"])


OUTPUT_KEYS = ("b_xlsx", "b_sum_pdf", "b_sheets_pdf", "b_full_xlsx",
               "b_zip_crit", "b_zip_sample")
HEADER_KEYS = {  # field header -> key widget kop
    "project": "b_sh_project", "client": "b_sh_client",
    "project_number": "b_sh_project_number", "job": "b_sh_job",
    "drawing_prefix": "b_sh_prefix", "revision": "b_sh_revision",
    "version": "b_sh_version", "date": "b_sh_date", "engineer": "b_sh_engineer",
    "checked_by": "b_sh_checked", "reviewer": "b_sh_reviewer",
    "status_text": "b_sh_status",
}


def _clear_outputs(st) -> None:
    """Buang file unduhan yang sudah disiapkan (hasil batch berubah)."""
    for k in OUTPUT_KEYS:
        st.session_state.pop(k, None)


def _header_now(st) -> dict:
    """Header dari isian kop di session_state (tanpa menggambar widget)."""
    return sheet_header(**{f: st.session_state[k] for f, k in HEADER_KEYS.items()
                           if k in st.session_state})


def _header_form(st) -> dict:
    """Isian kop lembar gambar dan header PDF (tidak ikut disimpan ke .json)."""
    d = sheet_header()
    with st.expander("Kop lembar gambar dan laporan"):
        c1, c2, c3, c4 = st.columns(4)
        out = {
            "project": c1.text_input("Proyek", d["project"], key="b_sh_project",
                                     help=HELP["sh_project"]),
            "client": c2.text_input("Klien", d["client"], key="b_sh_client",
                                    help=HELP["sh_client"]),
            "project_number": c3.text_input("No. proyek", d["project_number"],
                                            key="b_sh_project_number",
                                            help=HELP["sh_project_number"]),
            "job": c4.text_input("No. pekerjaan", d["job"], key="b_sh_job",
                                 help=HELP["sh_job"]),
            "drawing_prefix": c1.text_input(
                "Prefiks no. gambar", SHEET_DEFAULTS["drawing_prefix"],
                key="b_sh_prefix", help=HELP["sh_prefix"]),
            "revision": c2.text_input("Revisi", SHEET_DEFAULTS["revision"],
                                      key="b_sh_revision", help=HELP["sh_revision"]),
            "version": c3.text_input("Versi dokumen", d["version"],
                                     key="b_sh_version", help=HELP["sh_version"]),
            "date": c4.text_input("Tanggal", d["date"], key="b_sh_date",
                                  help=HELP["sh_date"]),
            "engineer": c1.text_input("Dibuat", d["engineer"], key="b_sh_engineer",
                                      help=HELP["sh_engineer"]),
            "checked_by": c2.text_input("Diperiksa", d["checked_by"],
                                        key="b_sh_checked", help=HELP["sh_checked"]),
            "reviewer": c3.text_input("Disetujui", d["reviewer"],
                                      key="b_sh_reviewer", help=HELP["sh_reviewer"]),
        }
        out["status_text"] = st.text_input(
            "Status (opsional, teks merah di kop)", SHEET_DEFAULTS["status_text"],
            key="b_sh_status", help=HELP["sh_status"])
    return sheet_header(**out)


def _show_results(st, res, forces, fcpe) -> None:
    mode = res.settings.bar_mode.value
    n_bad = int((res.runs.status != "OK").sum()) if not res.runs.empty else 0
    st.success(f"Selesai: {len(res.runs)} perhitungan, {n_bad} tidak OK, "
               f"{len(res.errors)} error.")
    for w in res.warnings:
        st.warning(w)
    for e in res.errors[:20]:
        st.error(e)

    st.markdown("**Ringkasan per bagian (maksimum seluruh stationing)**")
    summ = res.summary.copy()
    if not summ.empty:
        summ["Penulangan"] = [bars_text(r.D, r.s, r.n, r.zone, getattr(r, "bundle", 1))
                              for r in summ.itertuples()]
        st.dataframe(summ[["bagian", "Penulangan", "A_req", "station", "elem",
                           "part", "load", "n_bad"]].rename(columns={
                               "bagian": "Bagian", "A_req": "Perlu (mm²)",
                               "station": "Station", "load": "Kombinasi",
                               "n_bad": "Tidak OK"}),
                     width="stretch", hide_index=True)

    st.markdown("**Envelope penulangan per section**")
    st.dataframe(_cached(res, "env_wide",
                         lambda: envelope_wide(res.envelope)), width="stretch",
                 hide_index=True, height=420)

    # Fragmen: interaksi di satu bagian hanya menjalankan ulang bagian itu,
    # bukan seluruh halaman (unduhan/plot lain tidak dibangun ulang).
    @st.fragment
    def zone_section():
        """Diagram per bagian tulangan."""
        st.markdown("**Diagram per bagian**")
        kind = st.radio("Jenis diagram", ["envelope", "spaghetti"], horizontal=True,
                        key="b_zone_kind", format_func={
                            "envelope": "Envelope + penulangan",
                            "spaghetti": "Spaghetti (semua kombinasi)"}.get)
        if kind == "spaghetti":
            figs = _cached(res, "zone_spag", lambda: build_zone_spaghetti(
                res.detail, res.envelope, [s.station for s in res.sections]))
            st.caption("Garis tipis: kebutuhan tiap kombinasi (oranye = kombinasi E / "
                       "gempa). Merah tegas: terpasang; biru tua: envelope "
                       "kebutuhan; lingkaran ungu / silang hitam: kebutuhan / "
                       "terpasang tidak OK. Transversal diplot sebagai A/s (mm²/mm).")
        else:
            figs = _cached(res, f"zone_{mode}", lambda: build_batch_figures(
                res.envelope, mode, [s.station for s in res.sections]))
        st.caption("Titik kosong (abu-abu) = tulangan bagian tersebut tidak "
                   "perlu di station itu, misalnya torsi diabaikan (T_u <= "
                   "0.25 phi T_cr) sehingga A_l dan A_t tidak dihitung.")
        if figs:
            tabs = st.tabs([ZONE_LABEL[z] for z in figs])
            for tab, svg in zip(tabs, figs.values()):
                with tab:
                    st.image(svg, width="stretch")

    @st.fragment
    def cap_section():
        """Gaya vs tahanan, spaghetti, rasio."""
        st.markdown("**Gaya terfaktor vs tahanan terfaktor (M, V, T)**")
        basis = st.radio(
            "Dasar tahanan", ["design", "installed"], horizontal=True, key="b_basis",
            format_func={
                "design": "Hasil desain per kombinasi",
                "installed": "Tulangan envelope terpasang",
            }.get)
        runs = res.runs
        if basis == "installed":
            if res.installed is None:
                st.info("Semua kombinasi akan dihitung ulang dengan tulangan envelope "
                        "(A_s maksimum per tanda momen, sengkang dan A_t envelope).")
                if st.button("Hitung ulang dengan tulangan envelope"):
                    bar = st.progress(0.0, text="Verifikasi...")

                    def prog(i, n, label):
                        bar.progress(i / n, text=f"{i}/{n}  {label}")

                    res.installed = verify_installed(res, forces, fcpe, progress=prog)
                    bar.empty()
                    _clear_outputs(st)  # unduhan lama tidak memuat hasil terpasang
                    for name in ("cap_spag_installed", "cap_ratio_installed",
                                 "force_table_installed", "cap_gov_installed"):
                        _CACHE.pop((id(res), name), None)
                    st.rerun()  # seluruh halaman: unduhan & tabel ikut diperbarui
            runs = res.installed
        if runs is not None:
            if basis == "installed":
                n_bad = int((runs.status != "OK").sum())
                st.caption(f"Verifikasi tulangan terpasang: {n_bad} dari "
                           f"{len(runs)} perhitungan tidak OK (tanpa pemeriksaan "
                           "tata letak resume).")
            cap_kind = st.radio("Jenis plot", ["governing", "spaghetti", "ratio"],
                                horizontal=True, key="b_cap_kind", format_func={
                                    "governing": "Kombinasi penentu per station",
                                    "spaghetti": "Spaghetti (semua kombinasi)",
                                    "ratio": "Rasio gaya/tahanan"}.get)
            if cap_kind == "ratio":
                cap = _cached(res, f"cap_ratio_{basis}",
                              lambda: build_ratio_figures(runs, basis))
                st.caption("Setiap kombinasi dibagi tahanannya sendiri: di atas garis "
                           "1.0 tidak OK, di bawahnya aman terhadap gaya tersebut "
                           "(pemeriksaan lain, mis. tulangan longitudinal atau "
                           "minimum, tidak termasuk). Torsi di bawah 0.25 phi "
                           "T_cr boleh diabaikan (rasio 0). Lingkaran kosong: di "
                           "atas skala, termasuk tahanan = 0.")
            elif cap_kind == "spaghetti":
                cap = _cached(res, f"cap_spag_{basis}",
                              lambda: build_spaghetti_figures(runs, basis))
                st.caption("Garis tipis biru: gaya tiap kombinasi (oranye = kombinasi "
                           "E / gempa). Merah tegas / putus-putus: tahanan maksimum / "
                           "minimum antar kombinasi (phi M_n bergantung N_u, phi T_n "
                           "memakai sisa kaki sengkang setelah geser kombinasi itu); "
                           "hitam: tahanan kombinasi penentu, jadi garis tipis di "
                           "atas garis hitam belum tentu gagal. Lingkaran ungu: "
                           "setiap kombinasi yang gayanya > tahanannya sendiri, "
                           "silang hitam: tahanannya. Momen dipisah positif/negatif, "
                           "sumbu dibalik (momen negatif di atas).")
            else:
                st.caption("Tiap station: kombinasi penentu (rasio gaya/tahanan "
                           "terbesar); momen positif dan negatif dicari terpisah "
                           "(dua garis, sumbu dibalik). Torsi di bawah 0.25 phi T_cr "
                           "boleh diabaikan dan tidak ditandai.")
                cap = _cached(res, f"cap_gov_{basis}",
                              lambda: build_capacity_figures(runs))
            if cap:
                for tab, svg in zip(st.tabs(["Momen", "Geser", "Torsi"]), cap.values()):
                    with tab:
                        st.image(svg, width="stretch")

    @st.fragment
    def download_section():
        """Kop dan unduhan (dibuat on-demand)."""
        st.divider()
        st.subheader("📥 Unduh")
        header = _header_form(st)
        basis = st.session_state.get("b_basis", "design")
        st.caption("File dibuat saat tombol 'Siapkan' diklik (bukan setiap kali "
                   "halaman berubah), lalu tombol unduh muncul.")
        c1, c2 = st.columns(2)
        if c1.button("Siapkan Excel ringkasan", width="stretch",
                     help=HELP["dl_excel"]):
            with st.spinner("Menulis Excel ringkasan..."):
                st.session_state["b_xlsx"] = to_excel(res)
        if st.session_state.get("b_xlsx"):
            c1.download_button("⬇️ Excel (envelope, ringkasan, detail)",
                               st.session_state["b_xlsx"],
                               file_name=f"box_girder_batch_{mode}.xlsx",
                               mime="application/vnd.openxmlformats-officedocument."
                                    "spreadsheetml.sheet", width="stretch")
        if c2.button("Siapkan PDF ringkasan", width="stretch",
                     help=HELP["dl_pdf"]):
            with st.spinner("Menyusun PDF ringkasan..."):
                try:
                    st.session_state["b_sum_pdf"] = (
                        basis, summary_pdf(res, header, basis=basis))
                except Exception as e:  # noqa: BLE001
                    c2.error(f"Gagal membuat PDF ringkasan: {e}")
        ready_pdf = st.session_state.get("b_sum_pdf")
        if ready_pdf:
            if ready_pdf[0] != basis:
                c2.caption("Disiapkan dengan dasar tahanan lain; siapkan ulang bila "
                           "perlu.")
            c2.download_button("⬇️ PDF ringkasan", ready_pdf[1],
                               file_name=f"box_girder_batch_{mode}.pdf",
                               mime="application/pdf", width="stretch")

        st.markdown("**Lembar gambar (A4 landscape, kop gambar teknik)**")
        if st.button("Siapkan PDF lembar gambar", help=HELP["sh_make"]):
            with st.spinner("Menyusun lembar gambar..."):
                try:
                    st.session_state["b_sheets_pdf"] = (
                        basis, sheets_pdf(res, header, basis=basis))
                except Exception as e:  # noqa: BLE001
                    st.error(f"Gagal membuat lembar gambar: {e}")
        ready = st.session_state.get("b_sheets_pdf")
        if ready:
            if ready[0] != basis:
                st.caption("Lembar disiapkan dengan dasar tahanan lain; siapkan ulang "
                           "bila perlu.")
            st.download_button("⬇️ PDF lembar gambar", ready[1],
                               file_name=f"box_girder_batch_{mode}_lembar.pdf",
                               mime="application/pdf")

        st.markdown("**Output lengkap (semua input dan hasil antara per kombinasi)**")
        st.caption("Satu sheet per kategori (Input, Penampang, Lentur, Geser, Torsi, "
                   "Cek, ...), satu baris per section x kombinasi. Sheet 'Terpasang - "
                   "...' ikut bila verifikasi tulangan envelope terpasang sudah "
                   "dijalankan. Pembuatan file bisa memakan waktu +/- 20-40 detik.")
        if st.button("Siapkan Excel output lengkap"):
            with st.spinner("Menulis Excel output lengkap..."):
                st.session_state["b_full_xlsx"] = full_excel(res)
        if st.session_state.get("b_full_xlsx"):
            st.download_button("⬇️ Excel output lengkap",
                               st.session_state["b_full_xlsx"],
                               file_name=f"box_girder_batch_{mode}_lengkap.xlsx",
                               mime="application/vnd.openxmlformats-officedocument."
                                    "spreadsheetml.sheet")

    @st.fragment
    def report_section():
        """Tabel gaya penentu dan laporan rinci."""
        st.markdown("**Laporan rinci (format laporan satu penampang)**")
        crit = critical_cases(res)
        labels = {s.key: s.label for s in res.sections}
        st.caption("Section kritis (penentu tiap bagian): "
                   + "; ".join(f"{labels.get(k, k)} – {ld}" for k, ld in crit))

        header = _header_now(st)
        basis = st.session_state.get("b_basis", "design")
        tb_basis = ("installed" if basis == "installed"
                    and res.installed is not None else "design")
        table = _cached(res, f"force_table_{tb_basis}", lambda: section_force_table(
            res, res.installed if tb_basis == "installed" else res.runs))
        st.markdown("Gaya penentu per section (panduan memilih sampel)")
        how = ("tulangan terpasang" if tb_basis == "installed"
               else "desain per kombinasi")
        st.caption(
            f"Dasar tahanan: {how}. "
            "Untuk tiap section: kombinasi pemberi M_u+ / M_u− / V_u / T_u "
            "terbesar dan rasio gaya/tahanannya sendiri terbesar (M, V, T; torsi "
            f"yang boleh diabaikan = 0, {RATIO_CAP:g} = tahanan 0). Klik baris "
            "untuk menjadikannya sampel; klik judul kolom untuk mengurutkan.")
        flt = st.radio("Tampilkan", ["all", "bad", "crit"], horizontal=True,
                       key="b_tbl_filter", format_func={
                           "all": "Semua section", "bad": "Ada perhitungan tidak OK",
                           "crit": "Section kritis"}.get)
        shown = table
        if flt == "bad":
            shown = table[table["Tidak OK"] > 0]
        elif flt == "crit":
            ck = {k for k, _ in crit}
            shown = table[[(int(r.Elem), str(r.Part)) in ck
                           for r in table.itertuples()]]
        shown = shown.reset_index(drop=True)
        ratio_fmt = {f"Rasio {k}": st.column_config.NumberColumn(format="%.2f")
                     for k in "MVT"}
        event = st.dataframe(
            shown.style.map(lambda v: "color: #c0392b; font-weight: 600"
                            if isinstance(v, float) and v > 1 else "",
                            subset=[f"Rasio {k}" for k in "MVT"]),
            on_select="rerun", selection_mode="multi-row", hide_index=True,
            key="b_sec_table", height=320, column_config={
                "Station": st.column_config.NumberColumn(format="%g"),
                **ratio_fmt})
        st.download_button("⬇️ Tabel gaya penentu (CSV)",
                           table.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"box_girder_gaya_penentu_{tb_basis}.csv",
                           mime="text/csv")
        picked = [(int(shown.at[i, "Elem"]), str(shown.at[i, "Part"]))
                  for i in event.selection.rows if i < len(shown)]

        extra = st.multiselect(
            "Tambah section lain (cari manual)",
            options=[s.key for s in res.sections], format_func=lambda k: labels[k],
            key="b_samples")
        keys = list(dict.fromkeys(picked + list(extra)))
        choices = st.multiselect(
            "Laporan untuk kriteria", list(CRITERIA), default=list(CRITERIA),
            format_func=lambda c: CRITERIA[c][0], key="b_criteria",
            help="Satu PDF per kombinasi; kriteria dengan kombinasi yang sama "
                 "digabung.")
        rows_by_key = {(int(r["Elem"]), str(r["Part"])): r
                       for r in table.to_dict("records")}
        sample_list = []  # (key, kombinasi, alasan)
        for k in keys:
            row = rows_by_key.get(k)
            if row is not None:
                sample_list += sample_cases(row, choices)
        if keys:
            with st.expander("Kombinasi tambahan per section (opsional)"):
                for k in keys:
                    loads = sorted({f["load"] for f in forces.get(k, [])})
                    more = st.multiselect(labels[k], loads, key=f"b_more_{k}")
                    have = {ld for kk, ld, _ in sample_list if kk == k}
                    sample_list += [(k, ld, "pilihan manual") for ld in more
                                    if ld not in have]
        if sample_list:
            st.dataframe(pd.DataFrame(
                [{"Section": labels[k], "Kombinasi": ld, "Alasan": why}
                 for k, ld, why in sample_list]), hide_index=True)
            st.caption(f"{len(sample_list)} PDF akan dibuat untuk {len(keys)} section.")
        sample_cases_ = [(k, ld) for k, ld, _ in sample_list]
        sample_why = [why for _, _, why in sample_list]
        d1, d2 = st.columns(2)
        if d1.button("Buat ZIP PDF section kritis", width="stretch"):
            with st.spinner("Membuat laporan..."):
                st.session_state["b_zip_crit"] = reports_zip(crit, res, forces, fcpe,
                                                             header)[0]
        if st.session_state.get("b_zip_crit"):
            d1.download_button("⬇️ ZIP PDF section kritis",
                               st.session_state["b_zip_crit"],
                               file_name="box_girder_kritis.zip",
                               mime="application/zip", width="stretch")
        if sample_cases_ and d2.button("Buat ZIP PDF sampel", width="stretch"):
            with st.spinner("Membuat laporan..."):
                st.session_state["b_zip_sample"] = reports_zip(
                    sample_cases_, res, forces, fcpe, header, reasons=sample_why)[0]
        if st.session_state.get("b_zip_sample"):
            d2.download_button("⬇️ ZIP PDF sampel", st.session_state["b_zip_sample"],
                               file_name="box_girder_sampel.zip",
                               mime="application/zip", width="stretch")

    zone_section()
    cap_section()
    download_section()
    report_section()
