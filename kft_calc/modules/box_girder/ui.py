"""
Streamlit UI untuk modul kapasitas penampang box girder.

Entry point: box-girder-ui
Menjalankan: streamlit run kft_calc/modules/box_girder/ui.py

Nilai default = data model (Station 71, Elem 1021, Part J[1022]), 34 tendon
dengan f_pe per tendon.
"""

from datetime import datetime
from pathlib import Path

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.box_girder.context import build_report_context
from kft_calc.modules.box_girder.core import (
    BAR_DIAMETERS,
    AsMode,
    BarMode,
    BoxGirderInput,
    BoxGirderOutput,
    MomentSign,
    SegmentType,
    ShearProcedure,
    TendonLayer,
    calculate_box_girder,
    parse_tendon_text,
)
from kft_calc.modules.box_girder.defaults import (
    DEFAULT_TENDON_TEXT,
    ELEMENT_ID,
    FCPE_DEFAULT,
    FORCE_COMBO,
    FORCE_DEFAULTS,
    SECTION_DEFAULTS,
    SECTION_INFO,
)
from kft_calc.modules.box_girder.figures import (
    build_figures,
    fig_input_geometry,
    fig_input_tendon,
)
from kft_calc.modules.box_girder.ui_help import HELP
from kft_calc.shared.renderer import render_report
from kft_calc.shared.ui_state import file_stem, keyed, save_load_panel

REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"
MODULE_NAME = "box_girder"


def _num(st, key: str, label: str, value: float, step: float,
         min_value: float = 0.0, fmt: str | None = None,
         help: str | None = None) -> float:
    return st.number_input(
        label, min_value=min_value, step=step, format=fmt, help=help,
        key=keyed(st, key, value),
    )


def _y_t_from_overrides(ov: dict, h: float) -> float | None:
    """y_t untuk gambar notasi dari input manual (aturan sama dengan core)."""
    if ov.get("y_t_override"):
        return ov["y_t_override"]
    st_, sb, ig = (ov.get(k) for k in ("S_top_override", "S_bot_override",
                                       "I_g_override"))
    if st_ and ig:
        return ig / st_
    if st_ and sb:
        return h * sb / (st_ + sb)
    return None


def _show_notation(st, build) -> None:
    """Tampilkan gambar notasi; geometri tidak valid -> peringatan."""
    try:
        st.image(build(), use_container_width=True)
    except Exception as e:  # noqa: BLE001 - input sementara bisa belum konsisten
        st.warning(f"Gambar notasi belum bisa digambar dari input ini: {e}")


def _tendon_frame(tendons: list[TendonLayer], pd):
    """Tabel tendon (ID, A_ps, y_p) untuk st.data_editor."""
    return pd.DataFrame(
        [{"ID": t.id, "A_ps": t.A_ps, "y_p": t.y_p, "x_p": t.x_p, "f_pe": t.f_pe}
         for t in tendons],
        columns=["ID", "A_ps", "y_p", "x_p", "f_pe"],
    )


ENUM_KEYS = {
    "in_moment_sign": MomentSign, "in_segment_type": SegmentType,
    "in_shear_procedure": ShearProcedure, "in_As_mode": AsMode,
    "in_bar_mode": BarMode, "in_output_format": OutputFormat,
}


def _apply_extra(extra: dict) -> None:
    """Muat tabel tendon dari file input (dipanggil di callback unggah)."""
    import pandas as pd
    import streamlit as st

    rows = extra.get("tendons")
    if rows is None:
        return
    st.session_state["tendon_df"] = pd.DataFrame(
        rows, columns=["ID", "A_ps", "y_p", "x_p", "f_pe"]).astype(
        {"A_ps": float, "y_p": float, "x_p": float, "f_pe": float})
    st.session_state["tendon_ver"] = st.session_state.get("tendon_ver", 0) + 1


def _show_result(st, inputs: BoxGirderInput, result: BoxGirderOutput) -> None:
    """Tampilkan ringkasan dan detail hasil."""
    st.subheader("📊 Ringkasan Hasil")
    flex_ratio = inputs.M_u / result.M_r_governing
    if result.shear_general is not None:
        shear_ratio = result.shear_general.ratio
        shear_label = "Geser per web (5.7.3)"
    else:
        shear_ratio = result.shear_segmental.ratio
        shear_label = "Geser box (5.12.5.3.8)"
    max_ratio = max(c.ratio for c in result.checks)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Lentur M_u / M_r", f"{flex_ratio:.3f}")
    c2.metric(shear_label, f"{shear_ratio:.3f}")
    c3.metric(
        "Torsi",
        "Diperhitungkan" if result.torsion.required else "Diabaikan",
        help=f"T_u vs 0.25 phi T_cr = {result.torsion.T_lim:.1f} kN.m",
    )
    c4.metric(
        "Status",
        "✅ OK" if result.status == "OK" else "❌ NOT OK",
        help=f"Rasio maksimum {max_ratio:.3f}",
    )

    st.markdown("**Rekapitulasi pemeriksaan**")
    st.dataframe(
        [
            {
                "Pemeriksaan": c.name,
                "Pasal": c.clause,
                "Satuan": c.unit,
                "Kebutuhan": c.demand,
                "Kapasitas": c.capacity,
                "Rasio": c.ratio,
                "Status": c.status,
            }
            for c in result.checks
        ],
        use_container_width=True,
        hide_index=True,
    )

    if result.as_design is not None:
        d = result.as_design
        st.markdown("**Desain A_s lentur (iterasi biseksi)**")
        head = (f"M_r,perlu = {d.target:.1f} kN.m · "
                f"M_r (A_s = 0) = {d.M_r0:.1f} kN.m · ")
        if d.check_long:
            head += f"A_s,lentur = {d.A_s_req_flex:.0f} mm² · "
        if d.D:
            st.write(head + f"A_s,perlu = {d.A_s_req:.0f} mm² "
                     f"(menentukan: {d.governs}) → terpasang "
                     f"{d.n_bars} D{d.D:.0f} @ {d.spacing:.0f} mm = "
                     f"{d.A_s_prov:.0f} mm²")
        else:
            st.write(head + "tendon saja sudah memenuhi, A_s lentur tidak perlu.")
        if not d.ok:
            st.warning(d.note)

    if result.schedule:
        st.markdown("**Resume tulangan (diameter–spasi)**")

        def _bars(r):
            if not r.D:
                return "-"
            if r.zone == "stirrup":
                return f"{r.n} kaki D{r.D:.0f}-{r.spacing:.0f}"
            if r.n == 0:
                return f"D{r.D:.0f}-{r.spacing:.0f}"
            b = f"{r.bundle}" if r.bundle > 1 else ""
            return f"{r.n} {b}D{r.D:.0f}-{r.spacing:.0f}"

        st.dataframe(
            [
                {
                    "Lokasi": r.location,
                    "ℓ (mm)": f"{r.length:.0f}" if r.length else "-",
                    "Perlu (mm²)": r.A_req,
                    "Penulangan": _bars(r),
                    "Terpasang (mm²)": r.A_prov,
                    "Status": r.status,
                }
                for r in result.schedule
            ],
            use_container_width=True,
            hide_index=True,
        )

    f = result.flexure
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("**Lentur (metode pendekatan)**")
        st.table({
            "Parameter": ["c", "a", "Perilaku", "f_ps", "M_n", "eps_t / phi",
                          "M_r", "M_cr"],
            "Nilai": [
                f"{f.c:.1f} mm",
                f"{f.a:.1f} mm",
                "penampang persegi" if f.is_rectangular else "penampang T",
                f"{f.fps:.1f} MPa",
                f"{f.M_n:.1f} kN.m",
                f"{f.eps_t:.5f} / {f.phi:.3f}",
                f"{f.M_r:.1f} kN.m",
                f"{result.min_reinf.M_cr:.1f} kN.m",
            ],
        })
        sc = result.strain_compat
        if sc is not None:
            st.caption(
                f"Kompatibilitas regangan: c = {sc.c:.1f} mm, "
                f"M_r = {sc.M_r:.1f} kN.m ({sc.n_iter} iterasi). "
                f"Governing: {result.flexure_governing}."
            )
        else:
            st.caption(result.strain_compat_note)
    with col_r:
        t = result.torsion
        if result.shear_general is not None:
            g = result.shear_general
            st.markdown("**Geser per web (5.7.3)**")
            rows = {
                "d_v": f"{g.d_v:.1f} mm",
                "eps_s": f"{g.eps_s:.6f}",
                "theta / beta": f"{g.theta:.2f} deg / {g.beta:.3f}",
                "V_c": f"{g.V_c:.1f} kN",
                "V_s": f"{g.V_s:.1f} kN",
                "phi V_n": f"{g.phi_V_n:.1f} kN",
                "s_max": f"{g.s_max:.0f} mm",
            }
        else:
            s = result.shear_segmental
            st.markdown("**Geser seluruh box (5.12.5.3.8)**")
            rows = {
                "d": f"{s.d:.1f} mm",
                "K": f"{s.K:.3f}",
                "V_u*": f"{s.V_u_star:.1f} kN",
                "V_c": f"{s.V_c:.1f} kN",
                "V_s": f"{s.V_s:.1f} kN",
                "phi V_n": f"{s.phi_V_n:.1f} kN",
                "s_max": f"{s.s_max:.0f} mm",
            }
        rows["T_cr"] = f"{t.T_cr:.1f} kN.m"
        if t.required:
            rows["A_t/s"] = f"{t.At_s_req:.4f} mm2/mm"
            rows["Kaki luar perlu/ada"] = f"{t.leg_req:.4f} / {t.leg_prov:.4f}"
            rows["A_l torsi"] = f"{t.A_l:.0f} mm2"
        st.table({"Parameter": list(rows), "Nilai": list(rows.values())})


def main() -> None:
    """Fungsi utama Streamlit UI: input di halaman utama (tab), hasil di bawah."""
    import pandas as pd
    import streamlit as st

    st.set_page_config(
        page_title="Box Girder Capacity - AASHTO 2020",
        page_icon="🌉",
        layout="wide",
    )
    st.title("🌉 Kapasitas Penampang Box Girder Prategang")
    st.caption(
        "Strength Limit State — AASHTO LRFD Bridge Design Specifications 2020 "
        "(lentur, geser, torsi). Box satu sel, bonded tendon."
    )
    D = SECTION_DEFAULTS

    page = st.radio("Halaman", ["Satu penampang", "Batch semua section"],
                    horizontal=True, label_visibility="collapsed", key="page",
                    help=HELP["page"])
    if page == "Batch semua section":
        from kft_calc.modules.box_girder import batch_ui

        batch_ui.render(st)
        return

    io_slot = st.container()
    st.subheader("⚙️ Parameter Input")
    (tab_opt, tab_mat, tab_geo, tab_tdn, tab_reb, tab_frc,
     tab_rep) = st.tabs([
        "Opsi & faktor", "Material", "Geometri & properti", "Tendon",
        "Tulangan", "Gaya", "Laporan",
    ])

    # ── Opsi & faktor tahanan ──
    with tab_opt:
        c1, c2 = st.columns(2)
        with c1:
            moment_sign = st.radio(
                "Tanda momen",
                options=[MomentSign.NEGATIVE, MomentSign.POSITIVE],
                format_func=lambda x: (
                    "Negatif (pelat bawah tertekan)"
                    if x == MomentSign.NEGATIVE
                    else "Positif (flens atas tertekan)"
                ),
                key=keyed(st, "in_moment_sign", MomentSign.NEGATIVE),
                help=HELP["moment_sign"],
            )
            segment_type = st.selectbox(
                "Jenis konstruksi",
                options=list(SegmentType),
                format_func=lambda x: {
                    SegmentType.NON_SEGMENTAL: "Non-segmental (cor di tempat)",
                    SegmentType.SEGMENTAL_CIP: "Segmental cor di tempat",
                    SegmentType.SEGMENTAL_PRECAST: "Segmental pracetak",
                }[x],
                key=keyed(st, "in_segment_type", SegmentType.NON_SEGMENTAL),
                help=HELP["segment_type"],
            )
            proc_options = [ShearProcedure.GENERAL]
            if segment_type != SegmentType.NON_SEGMENTAL:
                proc_options.append(ShearProcedure.SEGMENTAL)
            if st.session_state.get("in_shear_procedure") not in proc_options:
                st.session_state["in_shear_procedure"] = ShearProcedure.GENERAL
            shear_procedure = st.selectbox(
                "Prosedur geser/torsi",
                options=proc_options,
                format_func=lambda x: (
                    "Pasal 5.7.3 (Prosedur Umum)"
                    if x == ShearProcedure.GENERAL
                    else "Pasal 5.12.5.3.8 (segmental)"
                ),
                key="in_shear_procedure", help=HELP["shear_procedure"],
            )
        with c2:
            st.markdown("**Faktor tahanan (5.5.4.2)**")
            phi_flexure_max = st.number_input(
                "phi lentur maksimum (batas atas Pers. 5.5.4.2-1)",
                min_value=0.75, max_value=1.0, step=0.05, format="%.2f",
                key=keyed(st, "in_phi_flexure_max", 1.0),
                help=HELP["phi_flexure_max"],
            )
            phi_v = st.number_input(
                "phi_v geser dan torsi", min_value=0.01, max_value=1.0,
                step=0.05, format="%.2f", key=keyed(st, "in_phi_v", 0.90),
                help=HELP["phi_v"],
            )
            phi_c = st.number_input(
                "phi_c aksial (suku N_u pada 5.7.3.5-1)", min_value=0.01,
                max_value=1.0, step=0.05, format="%.2f",
                key=keyed(st, "in_phi_c", 0.75), help=HELP["phi_c"],
            )

    # ── Material ──
    with tab_mat:
        c1, c2, c3 = st.columns(3)
        with c1:
            fc = _num(st, "in_fc", "f'c (MPa)", 50.0, 5.0, 1.0, help=HELP["fc"])
            fpe = _num(st, "in_fpe", "f_pe global - untuk tendon tanpa f_pe (MPa)",
                       1100.0, 10.0, 1.0, help=HELP["fpe"])
            fy = _num(st, "in_fy", "f_y tulangan & sengkang (MPa)", 420.0, 10.0, 1.0,
                      help=HELP["fy"])
        with c2:
            fpu = _num(st, "in_fpu", "f_pu (MPa)", 1860.0, 10.0, 1.0, help=HELP["fpu"])
            fpy_ratio = _num(st, "in_fpy_ratio", "f_py / f_pu", 0.90, 0.01, 0.5, "%.2f",
                             help=HELP["fpy_ratio"])
            lam = _num(st, "in_lam", "lambda (beton ringan)", 1.0, 0.05, 0.5, "%.2f",
                       help=HELP["lam"])
        with c3:
            wc = _num(st, "in_wc", "w_c (kg/m3)", 2400.0, 50.0, 1000.0, help=HELP["wc"])
            Ep = _num(st, "in_Ep", "E_p (MPa)", 197000.0, 1000.0, 1.0, help=HELP["Ep"])
            Es = _num(st, "in_Es", "E_s (MPa)", 200000.0, 1000.0, 1.0, help=HELP["Es"])

    # ── Geometri & properti ──
    overrides = {}
    with tab_geo:
        fig_slot = st.expander("Ilustrasi notasi dimensi", expanded=True)
        c1, c2, c3 = st.columns(3)
        with c1:
            h = _num(st, "in_h", "h - tinggi box (mm)", D["h"], 50.0, 1.0, "%.3f",
                     help=HELP["h"])
            b_top = _num(st, "in_b_top", "b_atas - lebar efektif pelat atas (mm)",
                         D["b_top"], 100.0, 1.0, help=HELP["b_top"])
            t_top = _num(st, "in_t_top", "t_atas - tebal pelat atas (mm)", D["t_top"],
                         10.0, 1.0, "%.3f", help=HELP["t_top"])
        with c2:
            t_web = _num(st, "in_t_web", "t_web - tebal 1 web (mm)", D["t_web"], 10.0,
                         1.0, help=HELP["t_web"])
            b_bot = _num(st, "in_b_bot", "b_bawah - lebar pelat bawah (mm)", D["b_bot"],
                         100.0, 1.0, help=HELP["b_bot"])
            t_bot = _num(st, "in_t_bot", "t_bawah - tebal pelat bawah (mm)", D["t_bot"],
                         10.0, 1.0, "%.3f", help=HELP["t_bot"])
        with c3:
            d_duct = _num(st, "in_d_duct", "Diameter duct web (mm)", 100.0, 5.0, 0.0,
                          help=HELP["d_duct"])
            duct_grouted = st.checkbox("Duct grouted",
                                       key=keyed(st, "in_duct_grouted", True),
                                       help=HELP["duct_grouted"])
            b_cant = None
            if st.checkbox("Web miring - input panjang kantilever b_kant",
                           key=keyed(st, "in_use_b_cant", False),
                           help=HELP["use_b_cant"]):
                b_cant = st.number_input(
                    "b_kant - panjang kantilever tiap sisi (mm)", min_value=0.0,
                    step=50.0, help=HELP["b_cant"],
                    key=keyed(st, "in_b_cant",
                              max((b_top - b_bot) / 2 - 500.0, 0.0)),
                )
                st.caption(f"Lebar luar sel atas = {b_top - 2 * b_cant:.0f} mm; "
                           f"bawah = {b_bot:.0f} mm.")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Properti penampang (opsional, dari model)**")
            if st.checkbox("Input manual A_g", key=keyed(st, "in_ovr_A_g", True),
                           help=HELP["ovr_A_g"]):
                overrides["A_g_override"] = st.number_input(
                    "A_g - luas penampang bruto (mm2)", min_value=0.0,
                    step=10000.0, format="%.2f",
                    key=keyed(st, "in_val_A_g", D["A_g_override"]), help=HELP["A_g"])
            if st.checkbox("Input manual I_g (Ix model)",
                           key=keyed(st, "in_ovr_I_g", True),
                           help=HELP["ovr_I_g"]):
                overrides["I_g_override"] = st.number_input(
                    "I_g - momen inersia bruto (mm4)", min_value=1.0,
                    step=1e10, format="%.6e", key=keyed(st, "in_val_I_g",
                                                        D["I_g_override"]),
                    help=HELP["I_g"])
            use_sc = st.checkbox(
                "Input manual Sc dari model (menentukan y_t)",
                key=keyed(st, "in_ovr_Sc", True),
                help=HELP["ovr_Sc"])
            if use_sc:
                overrides["S_top_override"] = st.number_input(
                    "Sc_top - modulus penampang serat atas (mm3)", min_value=1.0,
                    step=1e8, format="%.6e",
                    key=keyed(st, "in_val_Stop",
                              D["S_top_override"]), help=HELP["S_top"])
                if "I_g_override" not in overrides:
                    overrides["S_bot_override"] = st.number_input(
                        "Sc_bottom - modulus penampang serat bawah (mm3)",
                        min_value=1.0, step=1e8,
                        format="%.6e", help=HELP["S_bot"],
                        key=keyed(st, "in_val_Sbot", D["S_bot_override"]))
                else:
                    st.caption("y_t = I_g / Sc_top; Sc_bottom tidak dipakai.")
            elif st.checkbox("Input manual y_t", key=keyed(st, "in_ovr_y_t", False),
                             help=HELP["ovr_y_t"]):
                overrides["y_t_override"] = st.number_input(
                    "y_t - sumbu berat ke serat atas (mm)", min_value=0.0,
                    step=10.0, key=keyed(st, "in_val_y_t", 3071.3), format="%.6g",
                    help=HELP["y_t"])
            if st.checkbox("Input manual f_cpe", key=keyed(st, "in_ovr_f_cpe", True),
                           help=HELP["ovr_f_cpe"]):
                overrides["f_cpe_override"] = st.number_input(
                    "f_cpe - tegangan tekan prategang efektif di serat tarik, "
                    "dari model (MPa)", min_value=0.0, step=0.1,
                    key=keyed(st, "in_val_f_cpe", FCPE_DEFAULT), format="%.4f",
                    help=HELP["f_cpe"])
        with c2:
            st.markdown("**Geometri torsi (opsional, dari model)**")
            for key, label, default, step, on in (
                ("A_o", "A_o - luas dalam lintasan aliran geser (mm2)",
                 D["A_o_override"], 100000.0, True),
                ("p_h", "p_h - keliling garis sumbu sengkang (mm)",
                 D["p_h_override"], 100.0, True),
                ("A_cp", "A_cp - luas keliling luar beton (mm2)", 2.0e7, 100000.0,
                 False),
                ("p_c", "p_c - keliling luar beton (mm)", 3.0e4, 100.0, False),
                ("b_e", "b_e - tebal dinding efektif (mm)", D["b_e_override"], 10.0,
                 True),
            ):
                if st.checkbox(f"Input manual {key}",
                               key=keyed(st, f"in_ovr_{key}", on),
                               help=HELP[f"ovr_{key}"]):
                    overrides[f"{key}_override"] = st.number_input(
                        label, min_value=1.0, step=step,
                        key=keyed(st, f"in_val_{key}", default), format="%.4f",
                        help=HELP[key])

    geo_now = {"h": h, "b_top": b_top, "t_top": t_top, "b_bot": b_bot,
               "t_bot": t_bot, "t_web": t_web, "b_cant": b_cant, "d_duct": d_duct,
               "y_t": _y_t_from_overrides(overrides, h)}
    with fig_slot:
        _show_notation(st, lambda: fig_input_geometry(geo_now))

    # ── Tendon multi-layer ──
    with tab_tdn:
        tdn_slot = st.expander("Ilustrasi asal pengukuran y_p dan x_p",
                               expanded=True)
        if "tendon_df" not in st.session_state:
            st.session_state["tendon_df"] = _tendon_frame(
                parse_tendon_text(DEFAULT_TENDON_TEXT), pd)
            st.session_state["tendon_ver"] = 0
        c1, c2 = st.columns([3, 2])
        with c2:
            st.markdown("**Tempel data tendon**")
            st.caption("Format: `Aps <ID> <nilai>`, `yp <ID> <nilai>`, opsional "
                       "`xp <ID> <nilai>` dan `fpe <ID> <nilai>` per baris (y_p dari "
                       "serat atas, x_p dari centerline, kiri negatif), atau "
                       "`<ID> <A_ps> <y_p> [<x_p> [<f_pe>]]`.")
            pasted = st.text_area("Data tendon", height=200,
                                  key=keyed(st, "in_tendon_text", ""),
                                  label_visibility="collapsed",
                                  help=HELP["tendon_text"])
            if st.button("Terapkan ke tabel", use_container_width=True):
                try:
                    st.session_state["tendon_df"] = _tendon_frame(
                        parse_tendon_text(pasted), pd)
                    st.session_state["tendon_ver"] += 1
                    st.rerun()
                except ValueError as e:
                    st.error(f"Data tendon tidak valid: {e}")
        with c1:
            st.markdown("**Tabel tendon** (y_p dari serat atas, x_p dari "
                        "centerline box)")
            df = st.data_editor(
                st.session_state["tendon_df"], num_rows="dynamic",
                use_container_width=True, height=320,
                key=f"tendon_editor_{st.session_state['tendon_ver']}",
                column_config={
                    "ID": st.column_config.TextColumn(
                        "ID tendon", help=HELP["tendon_id"]),
                    "A_ps": st.column_config.NumberColumn(
                        "A_ps (mm2)", min_value=0.0, help=HELP["tendon_A_ps"]),
                    "y_p": st.column_config.NumberColumn(
                        "y_p (mm)", min_value=0.0, help=HELP["tendon_y_p"]),
                    "x_p": st.column_config.NumberColumn(
                        "x_p (mm)", help=HELP["tendon_x_p"]),
                    "f_pe": st.column_config.NumberColumn(
                        "f_pe (MPa)", min_value=0.0, help=HELP["tendon_f_pe"]),
                },
            )
        tendons = [
            TendonLayer(id=str(row["ID"] or ""), A_ps=float(row["A_ps"]),
                        y_p=float(row["y_p"]),
                        x_p=None if pd.isna(row["x_p"]) else float(row["x_p"]),
                        f_pe=None if pd.isna(row["f_pe"]) else float(row["f_pe"]))
            for _, row in df.dropna(subset=["A_ps", "y_p"]).iterrows()
            if row["A_ps"] > 0 and row["y_p"] > 0
        ]
        if tendons:
            A_tot = sum(t.A_ps for t in tendons)
            y_c = sum(t.A_ps * t.y_p for t in tendons) / A_tot
            f_avg = sum(t.A_ps * (t.f_pe if t.f_pe is not None else fpe)
                        for t in tendons) / A_tot
            m1, m2 = c2.columns(2)
            m1.metric("Jumlah tendon", len(tendons))
            m2.metric("A_ps total (mm²)", f"{A_tot:,.0f}")
            m3, m4 = c2.columns(2)
            m3.metric("y_p,c (mm)", f"{y_c:.1f}")
            m4.metric("f_pe rata-rata (MPa)", f"{f_avg:.1f}")
        with tdn_slot:
            _show_notation(st, lambda: fig_input_tendon(geo_now, tendons))

    # ── Tulangan ──
    with tab_reb:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("**Tulangan non-prategang sisi tarik**")
            As_mode = st.radio(
                "Penentuan A_s",
                options=[AsMode.GIVEN, AsMode.DESIGN],
                key=keyed(st, "in_As_mode", AsMode.DESIGN),
                format_func=lambda x: (
                    "Input A_s" if x == AsMode.GIVEN
                    else "Desain (iterasi: lentur, tulangan minimum, 5.7.3.5)"
                ),
                help=HELP["As_mode"],
            )
            A_s = 20000.0
            if As_mode == AsMode.GIVEN:
                A_s = _num(st, "in_A_s",
                           "A_s - tulangan non-prategang sisi tarik (mm2)",
                           20000.0, 500.0, 0.0, help=HELP["A_s"])
            d_s = _num(st, "in_d_s", "d_s - A_s dari serat tekan (mm)",
                       round(D["h"] - 100.0, 1), 5.0, 1.0, help=HELP["d_s"])
        with c2:
            st.markdown("**Mode penulangan (semua tulangan)**")
            bar_mode = st.radio(
                "Mode", options=[BarMode.SPACING, BarMode.DIAMETER, BarMode.CHECK],
                format_func=lambda x: {
                    BarMode.SPACING: "Input spasi → output diameter",
                    BarMode.DIAMETER: "Input diameter → output spasi (bulat 50 mm)",
                    BarMode.CHECK: "Cek (input diameter dan spasi)",
                }[x],
                label_visibility="collapsed", help=HELP["bar_mode"],
                key=keyed(st, "in_bar_mode", BarMode.SPACING),
            )
            use_s = bar_mode in (BarMode.SPACING, BarMode.CHECK)
            use_d = bar_mode in (BarMode.DIAMETER, BarMode.CHECK)
            cover = _num(st, "in_cover", "Selimut beton ke sengkang (mm, untuk sketsa)",
                         50.0,
                         5.0, 10.0, help=HELP["cover"])
            k1, k2 = st.columns(2)
            n_legs = int(k1.number_input(
                "Kaki sengkang per web (min)", min_value=2, max_value=12, step=1,
                key=keyed(st, "in_n_legs", 2), help=HELP["n_legs"]))
            n_legs_max = int(k2.number_input(
                "Maks kaki (desain otomatis)", min_value=2, max_value=12, step=1,
                key=keyed(st, "in_n_legs_max", 6), help=HELP["n_legs_max"]))
        with c3:
            st.markdown("**Tulangan per kelompok**")
            st.caption("A_l pelat mengikuti tulangan utama lentur pelat; A_t pelat "
                       "didesain terpisah dari sengkang web.")
            bars = {}
            for key_s, key_d, label, s0, d0 in (
                ("s_slab_bar", "D_slab_bar", "Pelat (lentur + A_l)", 150.0, 32.0),
                ("s_web_bar", "D_web_bar", "Web (A_l, muka luar)", 200.0, 22.0),
                ("s", "d_stirrup", "Sengkang web", 150.0, 19.0),
                ("s_at", "D_at", "A_t pelat atas/bawah", 150.0, 16.0),
            ):
                cs, cd = st.columns(2) if (use_s and use_d) else (st, st)
                if use_s:
                    bars[key_s] = cs.number_input(
                        f"s - {label} (mm)", min_value=50.0,
                        max_value=450.0 if key_s == "s_web_bar" else 1000.0,
                        step=25.0, key=keyed(st, f"in_{key_s}", s0),
                        help=HELP["bar_s"])
                if use_d:
                    bars[key_d] = cd.selectbox(
                        f"D - {label}", options=list(BAR_DIAMETERS),
                        format_func=lambda d: f"D{d:.0f}",
                        key=keyed(st, f"in_{key_d}", d0),
                        help=HELP["bar_D"])

        ratios = {}
        with st.expander("Proporsi tulangan (opsional)"):
            if st.checkbox("Proporsi A_l torsi manual",
                           key=keyed(st, "in_ovr_al", False),
                           help=HELP["ovr_al"]):
                st.caption("Jumlah keempat porsi harus 1.0.")
                cols = st.columns(4)
                for col, (key, label, default) in zip(cols, (
                    ("Al_ratio_top", "Porsi pelat atas", 0.363),
                    ("Al_ratio_bot", "Porsi pelat bawah", 0.363),
                    ("Al_ratio_web_left", "Porsi web kiri", 0.137),
                    ("Al_ratio_web_right", "Porsi web kanan", 0.137),
                )):
                    ratios[key] = col.number_input(
                        label, min_value=0.0, max_value=1.0, step=0.01,
                        format="%.3f", key=keyed(st, f"in_{key}", default),
                        help=HELP["al_ratio"],
                    )
                st.caption(f"Jumlah = {sum(ratios.values()):.3f}")
            if st.checkbox("Porsi A_s pelat atas di kantilever manual",
                           key=keyed(st, "in_ovr_as", False),
                           help=HELP["ovr_as"]):
                ratios["As_ratio_cantilever"] = st.number_input(
                    "Porsi A_s di kantilever (momen negatif)", min_value=0.0,
                    max_value=1.0, step=0.05, format="%.3f",
                    key=keyed(st, "in_As_ratio_cantilever", 0.45),
                    help=HELP["As_ratio_cantilever"],
                )

    # ── Gaya terfaktor ──
    with tab_frc:
        st.caption("Gaya terfaktor bersamaan untuk seluruh box.")
        c1, c2, c3 = st.columns(3)
        with c1:
            M_u = _num(st, "in_M_u", "|M_u| (kN.m)", FORCE_DEFAULTS["M_u"], 1000.0, 0.0,
                       help=HELP["M_u"])
            V_u = _num(st, "in_V_u", "V_u (kN)", FORCE_DEFAULTS["V_u"], 100.0, 0.0,
                       help=HELP["V_u"])
        with c2:
            V_p = _num(st, "in_V_p", "V_p (kN)", FORCE_DEFAULTS["V_p"], 100.0, 0.0,
                       help=HELP["V_p"])
            T_u = _num(st, "in_T_u", "T_u (kN.m)", FORCE_DEFAULTS["T_u"], 100.0, 0.0,
                       help=HELP["T_u"])
        with c3:
            N_u = st.number_input("N_u, tarik positif (kN)", step=100.0,
                                  key=keyed(st, "in_N_u", FORCE_DEFAULTS["N_u"]),
                                  help=HELP["N_u"])
        st.caption(f"Bawaan: kombinasi {FORCE_COMBO} di Station "
                   f"{SECTION_INFO['station']} (penentu envelope), V_p = 0 karena "
                   "pengaruh prategang sudah ada di gaya model.")

    # ── Informasi laporan ──
    with tab_rep:
        c1, c2, c3 = st.columns(3)
        with c1:
            station = st.text_input("Station",
                                    key=keyed(st, "in_station",
                                              SECTION_INFO["station"]),
                                    help=HELP["station"])
            elem = st.text_input("Elem", key=keyed(st, "in_elem", SECTION_INFO["elem"]),
                                 help=HELP["elem"])
            part = st.text_input("Part", key=keyed(st, "in_part", SECTION_INFO["part"]),
                                 help=HELP["part"])
            element_id = st.text_input("ID Elemen (nama file)",
                                       key=keyed(st, "in_element_id",
                                                 ELEMENT_ID), help=HELP["element_id"])
        with c2:
            client = st.text_input("Nama Klien", key=keyed(st, "in_client", "Client"),
                                   help=HELP["client"])
            project = st.text_input("Nama Proyek",
                                    key=keyed(st, "in_project", "Project"),
                                    help=HELP["project"])
            project_number = st.text_input("Nomor Proyek",
                                           key=keyed(st, "in_project_number", "0001"),
                                           help=HELP["project_number"])
            job = st.text_input("Nomor Pekerjaan", key=keyed(st, "in_job", "001"),
                                help=HELP["job"])
        with c3:
            version = st.text_input("Versi Dokumen", key=keyed(st, "in_version", "V1"),
                                    help=HELP["version"])
            engineer = st.text_input("Engineer", key=keyed(st, "in_engineer", "KFT"),
                                     help=HELP["engineer"])
            checked_by = st.text_input("Checked By",
                                       key=keyed(st, "in_checked_by", "AD"),
                                       help=HELP["checked_by"])
            reviewer = st.text_input("Reviewer", key=keyed(st, "in_reviewer", "AD"),
                                     help=HELP["reviewer"])
            output_format = st.radio(
                "Format output",
                options=[OutputFormat.PDF, OutputFormat.TYP],
                format_func=lambda x: (
                    "📑 PDF (default)" if x == OutputFormat.PDF else "📝 Typst (.typ)"
                ),
                horizontal=True, help=HELP["output_format"],
                key=keyed(st, "in_output_format", OutputFormat.PDF),
            )

    with io_slot:
        save_load_panel(
            st, MODULE_NAME, stem=file_stem(MODULE_NAME, project, element_id),
            enum_keys=ENUM_KEYS, extra={"tendons": df.to_dict("records")},
            apply_extra=_apply_extra, result_key="box_girder",
            help_save=HELP["io_save"], help_load=HELP["io_load"],
        )

    # Nilai awal sengkang bila tidak diinput (mode spasi/diameter mendesainnya)
    bars.setdefault("d_stirrup", 19.0)
    bars.setdefault("s", 150.0)

    if st.button("🔢 Hitung", type="primary", use_container_width=True):
        try:
            inputs = BoxGirderInput(
                fc=fc, lam=lam, wc=wc, fpu=fpu, fpy_ratio=fpy_ratio, fpe=fpe,
                Ep=Ep, Es=Es, fy=fy, h=h, b_top=b_top, t_top=t_top, t_web=t_web,
                b_bot=b_bot, t_bot=t_bot, d_duct=d_duct,
                duct_grouted=duct_grouted, tendons=tendons, A_s=A_s, d_s=d_s,
                M_u=M_u, V_u=V_u, V_p=V_p, T_u=T_u, N_u=N_u,
                moment_sign=moment_sign, segment_type=segment_type,
                shear_procedure=shear_procedure, phi_flexure_max=phi_flexure_max,
                phi_v=phi_v, phi_c=phi_c, b_cant=b_cant, As_mode=As_mode,
                bar_mode=bar_mode, cover=cover, n_legs=n_legs,
                n_legs_max=max(n_legs_max, n_legs), **bars,
                **overrides, **ratios,
            )
        except Exception as e:
            st.session_state.pop("box_girder", None)
            st.error(f"❌ Input tidak valid:\n\n{e}")
            return
        st.session_state["box_girder"] = (inputs, calculate_box_girder(inputs))

    if "box_girder" not in st.session_state:
        st.info("Isi parameter pada tab di atas, lalu klik **Hitung**.")
        return

    inputs, result = st.session_state["box_girder"]
    _show_result(st, inputs, result)

    st.subheader("🖼️ Ilustrasi")
    figs = build_figures(inputs, result)
    names = ["Penampang", "Lentur", "Kompatibilitas regangan", "Geser", "Torsi",
             "Penulangan"]
    keys = ("section", "flexure", "strain", "shear", "torsion", "rebar")
    tabs = st.tabs(names)
    for tab, key in zip(tabs, keys):
        with tab:
            if figs[key]:
                st.image(figs[key], use_container_width=True)
            else:
                st.caption(result.strain_compat_note)

    st.divider()
    st.subheader("📥 Download Laporan")
    header_info = {
        "client": client,
        "project": project,
        "project_number": project_number,
        "job": job,
        "date": datetime.now().strftime("%d/%m/%Y"),
        "version": version,
        "engineer": engineer,
        "checked_by": checked_by,
        "reviewer": reviewer,
        "station": station,
        "elem": elem,
        "part": part,
    }
    context = build_report_context(inputs, result, header_info, element_id)
    try:
        report_bytes = render_report(REPORT_TEMPLATE, context, output_format)
        st.download_button(
            label=f"⬇️ Unduh ({output_format.value.upper()})",
            data=report_bytes,
            file_name=build_output_filename(MODULE_NAME, element_id, output_format),
            mime=(
                "application/pdf"
                if output_format == OutputFormat.PDF
                else "text/plain"
            ),
            type="primary",
            use_container_width=True,
        )
    except Exception as e:
        st.error(f"❌ Gagal menghasilkan laporan:\n\n{e}")
        st.warning(
            "💡 Tip: Coba pilih format TYP untuk mengunduh file Typst "
            "mentah dan compile secara manual."
        )


def run_ui() -> None:
    """Entry point skrip lama (pyproject.toml).

    Sama dengan `kft-calc ui box-girder`."""
    from kft_calc.launcher import launch_ui

    raise SystemExit(launch_ui("box-girder"))


if __name__ == "__main__":
    main()
