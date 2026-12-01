"""
Streamlit UI untuk modul punching shear pilecap.

Entry point: punching-shear-ui
Menjalankan: streamlit run kft_calc/modules/punching_shear/ui.py
"""

from datetime import datetime
from pathlib import Path

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.punching_shear.cli import _build_report_context
from kft_calc.modules.punching_shear.core import (
    PilePosition,
    PunchingShearInput,
    calculate_punching_shear,
)
from kft_calc.modules.punching_shear.figures import fig_input_punching
from kft_calc.modules.punching_shear.ui_help import HELP
from kft_calc.shared.renderer import render_report
from kft_calc.shared.ui_state import file_stem, keyed, save_load_panel

REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"
ENUM_KEYS = {"in_position": PilePosition, "in_output_format": OutputFormat}


def main() -> None:
    """Fungsi utama Streamlit UI."""
    import streamlit as st

    st.set_page_config(
        page_title="Punching Shear Pilecap - AASHTO 2020",
        page_icon="🏗️",
        layout="wide",
    )

    st.title("🏗️ Punching Shear Capacity - Pilecap")
    st.caption("Referensi: AASHTO LRFD Bridge Design Specifications 2020")

    with st.sidebar:
        io_slot = st.container()
        st.header("⚙️ Parameter Input")

        st.subheader("Beban")
        P_u = st.number_input(
            "P_u - Beban aksial terfaktor (kN)",
            min_value=1.0,
            max_value=100000.0,
            step=100.0,
            help=HELP["P_u"],
            key=keyed(st, "in_P_u", 12100.0),
        )

        st.subheader("Material")
        fc = st.number_input(
            "f'c - Kuat tekan beton (MPa)",
            min_value=1.0,
            max_value=100.0,
            step=5.0,
            help=HELP["fc"],
            key=keyed(st, "in_fc", 35.0),
        )

        st.subheader("Geometri Tiang")
        D = st.number_input(
            "D - Diameter tiang (mm)",
            min_value=100.0,
            max_value=5000.0,
            step=100.0,
            help=HELP["D"],
            key=keyed(st, "in_D", 1800.0),
        )

        st.subheader("Geometri Pilecap")
        t = st.number_input(
            "t - Tebal pilecap (mm)",
            min_value=100.0,
            max_value=10000.0,
            step=100.0,
            help=HELP["t"],
            key=keyed(st, "in_t", 3000.0),
        )
        cover = st.number_input(
            "Cover - Selimut beton (mm)",
            min_value=10.0,
            max_value=200.0,
            step=5.0,
            help=HELP["cover"],
            key=keyed(st, "in_cover", 50.0),
        )
        a_1 = st.number_input(
            "a_1 - Jarak tepi pile ke tepi pilecap arah 1 (mm)",
            min_value=1.0,
            max_value=10000.0,
            step=50.0,
            help=HELP["a_1"],
            key=keyed(st, "in_a_1", 2597.6),
        )
        a_2 = st.number_input(
            "a_2 - Jarak tepi pile ke tepi pilecap arah 2 (mm)",
            min_value=1.0,
            max_value=10000.0,
            step=50.0,
            help=HELP["a_2"],
            key=keyed(st, "in_a_2", 2597.6),
        )

        st.subheader("Posisi Tiang")
        position = st.selectbox(
            "Pilih posisi tiang",
            options=[PilePosition.CORNER, PilePosition.EDGE, PilePosition.INNER],
            format_func=lambda x: {
                PilePosition.CORNER: "Corner (tiang ujung)",
                PilePosition.EDGE: "Edge (tiang tepi)",
                PilePosition.INNER: "Inner (tiang dalam)",
            }[x],
            help=HELP["position"],
            key=keyed(st, "in_position", PilePosition.CORNER),
        )

        st.subheader("b_o Override (Opsional)")
        use_bo_override = st.checkbox("Override b_o secara manual",
                                      help=HELP["use_bo_override"],
                                      key=keyed(st, "in_use_bo_override", False))
        bo_override = None
        if use_bo_override:
            bo_override = st.number_input(
                "b_o manual (mm)",
                min_value=1.0,
                max_value=100000.0,
                step=100.0,
                help=HELP["bo_override"],
                key=keyed(st, "in_bo_override", 10000.0),
            )

        st.divider()
        st.header("📋 Informasi Laporan")
        element_id = st.text_input(
            "ID Elemen", help=HELP["element_id"],
            key=keyed(st, "in_element_id", "PILECAP-01"))
        client = st.text_input(
            "Nama Klien", help=HELP["client"],
            key=keyed(st, "in_client", "Client"))
        project = st.text_input(
            "Nama Proyek", help=HELP["project"],
            key=keyed(st, "in_project", "Project"))
        project_number = st.text_input(
            "Nomor Proyek", help=HELP["project_number"],
            key=keyed(st, "in_project_number", "0001"))
        job = st.text_input(
            "Nomor Pekerjaan", help=HELP["job"],
            key=keyed(st, "in_job", "001"))
        version = st.text_input(
            "Versi Dokumen", help=HELP["version"],
            key=keyed(st, "in_version", "V1"))
        engineer = st.text_input(
            "Engineer", help=HELP["engineer"],
            key=keyed(st, "in_engineer", "KFT"))
        checked_by = st.text_input(
            "Checked By", help=HELP["checked_by"],
            key=keyed(st, "in_checked_by", "AD"))
        reviewer = st.text_input(
            "Reviewer", help=HELP["reviewer"],
            key=keyed(st, "in_reviewer", "AD"))

        st.divider()
        st.header("📄 Format Output")
        output_format = st.radio(
            "Pilih format output",
            options=[OutputFormat.PDF, OutputFormat.TYP],
            format_func=lambda x: (
                "📑 PDF (default)" if x == OutputFormat.PDF else "📝 Typst (.typ)"
            ),
            help=HELP["output_format"],
            key=keyed(st, "in_output_format", OutputFormat.PDF),
        )

        with io_slot:
            save_load_panel(
                st, "punching_shear", stem=file_stem("punching_shear", project,
                                                     element_id),
                enum_keys=ENUM_KEYS,
                help_save=HELP["io_save"], help_load=HELP["io_load"],
            )

    with st.expander("Ilustrasi notasi (denah tiang dan potongan pilecap)",
                     expanded=True):
        try:
            st.image(fig_input_punching(D, t, cover, a_1, a_2, position),
                     use_container_width=True)
        except Exception as e:  # noqa: BLE001 - input sementara bisa belum valid
            st.warning(f"Gambar notasi belum bisa digambar dari input ini: {e}")

    if st.button("🔢 Hitung", type="primary", use_container_width=True):
        try:
            inputs = PunchingShearInput(
                P_u=P_u,
                fc=fc,
                D=D,
                t=t,
                cover=cover,
                a_1=a_1,
                a_2=a_2,
                pile_position=position,
                b_o_override=bo_override,
            )
        except Exception as e:
            st.error(f"❌ Input tidak valid:\n\n{e}")
            return

        result = calculate_punching_shear(inputs)

        st.subheader("📊 Ringkasan Hasil")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric(label="V_r (kN)", value=f"{result.V_r:.1f}")
        col2.metric(label="P_u (kN)", value=f"{P_u:.1f}")
        col3.metric(label="Utilization", value=f"{result.utilization_ratio:.4f}")
        if result.status == "OK":
            col4.metric(label="Status", value="✅ OK")
        else:
            col4.metric(label="Status", value="❌ NOT OK")

        st.subheader("📋 Detail Perhitungan")
        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown("**Properti Geometri**")
            st.table(
                {
                    "Parameter": ["A", "c_1", "c_2", "d_v", "a_1", "a_2", "b_o"],
                    "Nilai": [
                        f"{result.A:.0f} mm2",
                        f"{result.c_1:.1f} mm",
                        f"{result.c_2:.1f} mm",
                        f"{result.d_v:.1f} mm",
                        f"{result.a_1:.1f} mm",
                        f"{result.a_2:.1f} mm",
                        f"{result.b_o:.1f} mm"
                        + (" (override)" if result.b_o_is_override else ""),
                    ],
                }
            )

        with col_right:
            st.markdown("**Kapasitas Geser**")
            st.table(
                {
                    "Parameter": [
                        "beta_c",
                        "phi_V",
                        "V_n1",
                        "V_n_max",
                        "V_n",
                        "V_r",
                    ],
                    "Nilai": [
                        f"{result.beta_c:.4f}",
                        f"{result.phi_V}",
                        f"{result.V_n1:.1f} kN",
                        f"{result.V_n_max:.1f} kN",
                        f"{result.V_n:.1f} kN",
                        f"{result.V_r:.1f} kN",
                    ],
                    "Referensi": [
                        "max(c1,c2)/min(c1,c2)",
                        "AASHTO",
                        "Eq. 5.12.8.6.3-1",
                        "Eq. 5.12.8.6.3-1",
                        "min(V_n1, V_n_max)",
                        "phi_V * V_n",
                    ],
                }
            )

        if result.status == "OK":
            st.success(
                f"✅ V_r = {result.V_r:.1f} kN >= P_u = {P_u:.1f} kN "
                "- Kapasitas memenuhi syarat."
            )
        else:
            st.error(
                f"❌ V_r = {result.V_r:.1f} kN < P_u = {P_u:.1f} kN "
                "- Kapasitas TIDAK memenuhi syarat."
            )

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
        }
        context = _build_report_context(inputs, result, header_info)

        try:
            report_bytes = render_report(REPORT_TEMPLATE, context, output_format)
            output_filename = build_output_filename(
                "punching_shear", element_id, output_format
            )
            mime = (
                "application/pdf" if output_format == OutputFormat.PDF else "text/plain"
            )
            st.download_button(
                label=f"⬇️ Unduh ({output_format.value.upper()})",
                data=report_bytes,
                file_name=output_filename,
                mime=mime,
                type="primary",
                use_container_width=True,
            )
        except Exception as e:
            st.error(f"❌ Gagal menghasilkan laporan:\n\n{e}")


def run_ui() -> None:
    """Entry point skrip lama (pyproject.toml).

    Sama dengan `kft-calc ui punching-shear`."""
    from kft_calc.launcher import launch_ui

    raise SystemExit(launch_ui("punching-shear"))


if __name__ == "__main__":
    main()
