"""
Streamlit UI untuk modul confinement pier bundar.

Entry point: confinement-ui
Menjalankan: streamlit run kft_calc/modules/confinement/ui.py
"""

from datetime import datetime
from pathlib import Path

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.confinement.core import (
    ConfinementInput,
    ConfinementOutput,
    calculate_metrics,
)
from kft_calc.modules.confinement.figures import fig_input_confinement
from kft_calc.modules.confinement.ui_help import HELP
from kft_calc.shared.renderer import render_report

# Path ke report template
REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"


def _build_report_context(
    inputs: ConfinementInput,
    result: ConfinementOutput,
    header_info: dict,
) -> dict:
    """Gabungkan input, output, dan header menjadi context untuk Jinja2."""
    ctx = inputs.model_dump()
    ctx.update(result.model_dump())
    ctx.update(header_info)
    ctx["Ag_fmt"] = f"{result.Ag:.0f}"
    ctx["Ac_fmt"] = f"{result.Ac:.0f}"
    return ctx


def main() -> None:
    """Fungsi utama Streamlit UI."""
    import streamlit as st

    st.set_page_config(
        page_title="Confinement Calculator — AASHTO",
        page_icon="🏗️",
        layout="wide",
    )

    st.title("🏗️ Perhitungan Tulangan Confinement Pier Bundar")
    st.caption("Referensi: AASHTO LRFD Bridge Design Specifications")

    # ─── SIDEBAR: Input Parameter ────────────────────────────────────────

    with st.sidebar:
        st.header("⚙️ Parameter Material & Geometri")

        st.subheader("Material")
        fc = st.number_input(
            "f'c — Kuat tekan beton (MPa)",
            min_value=1.0,
            max_value=100.0,
            value=30.0,
            step=5.0,
            help=HELP["fc"],
        )
        fyh = st.number_input(
            "fyh — Tegangan leleh tulangan transversal (MPa)",
            min_value=1.0,
            max_value=1000.0,
            value=420.0,
            step=10.0,
            help=HELP["fyh"],
        )

        st.subheader("Geometri")
        D = st.number_input(
            "D — Diameter kolom (mm)",
            min_value=100.0,
            max_value=10000.0,
            value=1500.0,
            step=100.0,
            help=HELP["D"],
        )
        cover = st.number_input(
            "Cover — Selimut beton (mm)",
            min_value=10.0,
            max_value=199.0,
            value=50.0,
            step=5.0,
            help=HELP["cover"],
        )
        d_sp = st.number_input(
            "d_sp — Diameter tulangan spiral (mm)",
            min_value=1.0,
            max_value=50.0,
            value=22.0,
            step=1.0,
            help=HELP["d_sp"],
        )

        st.divider()
        st.header("📋 Informasi Laporan")

        element_id = st.text_input("ID Elemen", value="PIER-01",
                                   help=HELP["element_id"])
        client = st.text_input("Nama Klien", value="Client", help=HELP["client"])
        project = st.text_input("Nama Proyek", value="Project", help=HELP["project"])
        project_number = st.text_input("Nomor Proyek", value="0001",
                                       help=HELP["project_number"])
        job = st.text_input("Nomor Pekerjaan", value="001", help=HELP["job"])
        version = st.text_input("Versi Dokumen", value="V1", help=HELP["version"])
        engineer = st.text_input("Engineer", value="KFT", help=HELP["engineer"])
        checked_by = st.text_input("Checked By", value="AD", help=HELP["checked_by"])
        reviewer = st.text_input("Reviewer", value="AD", help=HELP["reviewer"])

        st.divider()
        st.header("📄 Format Output")
        output_format = st.radio(
            "Pilih format output",
            options=[OutputFormat.PDF, OutputFormat.TYP],
            format_func=lambda x: (
                "📑 PDF (default)" if x == OutputFormat.PDF else "📝 Typst (.typ)"
            ),
            index=0,
            help=HELP["output_format"],
        )

    # ─── MAIN AREA: Kalkulasi & Hasil ─────────────────────────────────────

    with st.expander("Ilustrasi notasi (penampang dan spiral)", expanded=True):
        try:
            st.image(fig_input_confinement(D, cover, d_sp),
                     use_container_width=True)
        except Exception as e:  # noqa: BLE001 - input sementara bisa belum valid
            st.warning(f"Gambar notasi belum bisa digambar dari input ini: {e}")

    if st.button("🔢 Hitung", type="primary", use_container_width=True):
        # Validasi input
        try:
            inputs = ConfinementInput(fc=fc, fyh=fyh, D=D, cover=cover, d_sp=d_sp)
        except Exception as e:
            st.error(f"❌ Input tidak valid:\n\n{e}")
            return

        # Kalkulasi
        result = calculate_metrics(inputs)

        # ── Metric Cards ──
        st.subheader("📊 Ringkasan Hasil")
        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            label="ρs,req (governing)",
            value=f"{result.rho_s_req:.5f}",
        )
        col2.metric(
            label="s_design",
            value=f"{result.s_design:.1f} mm",
        )
        col3.metric(
            label="s_max",
            value=f"{result.s_max:.1f} mm",
        )

        if result.status == "OK":
            col4.metric(label="Status", value="✅ OK")
        else:
            col4.metric(label="Status", value="❌ NOT OK")

        # ── Detail Tabel ──
        st.subheader("📋 Detail Perhitungan")

        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown("**Properti Penampang**")
            st.table(
                {
                    "Parameter": ["dc", "Ag", "Ac"],
                    "Nilai": [
                        f"{result.dc:.1f} mm",
                        f"{result.Ag:.0f} mm²",
                        f"{result.Ac:.0f} mm²",
                    ],
                    "Keterangan": [
                        "Diameter inti kolom",
                        "Luas penampang kotor",
                        "Luas inti kolom",
                    ],
                }
            )

            st.markdown("**Rasio Volumetrik**")
            st.table(
                {
                    "Parameter": ["ρs1", "ρs2", "ρs,req"],
                    "Nilai": [
                        f"{result.rho_s1:.5f}",
                        f"{result.rho_s2:.5f}",
                        f"{result.rho_s_req:.5f}",
                    ],
                    "Referensi": [
                        "AASHTO Eq. 5.11.4.1.4-1",
                        "AASHTO Eq. 5.6.4.6-1",
                        f"max → {result.governing_eq}",
                    ],
                }
            )

        with col_right:
            st.markdown("**Spasi Tulangan**")
            st.table(
                {
                    "Parameter": [
                        "s_max1",
                        "s_max2",
                        "s_max",
                        "Asp",
                        "s_req",
                        "s_design",
                    ],
                    "Nilai": [
                        f"{result.s_max1:.1f} mm",
                        f"{result.s_max2:.1f} mm",
                        f"{result.s_max:.1f} mm",
                        f"{result.Asp:.1f} mm²",
                        f"{result.s_req:.1f} mm",
                        f"{result.s_design:.1f} mm",
                    ],
                    "Keterangan": [
                        "D/4",
                        "100 mm (≈4 in)",
                        "min(s_max1, s_max2)",
                        "Luas penampang spiral",
                        "4·Asp / (dc·ρs,req)",
                        "min(s_req, s_max)",
                    ],
                }
            )

            if result.status == "OK":
                st.success(
                    f"✅ s_design = {result.s_design:.1f} mm ≥ 25 mm — "
                    "Spasi memenuhi syarat kemudahan pelaksanaan."
                )
            else:
                st.error(
                    f"❌ s_design = {result.s_design:.1f} mm < 25 mm — "
                    "Spasi terlalu rapat. Berisiko terjadi keropos/honeycomb."
                )

        # ── Download Laporan ──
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
                "confinement", element_id, output_format
            )

            if output_format == OutputFormat.PDF:
                mime = "application/pdf"
            else:
                mime = "text/plain"

            st.download_button(
                label=f"⬇️ Unduh Laporan ({output_format.value.upper()})",
                data=report_bytes,
                file_name=output_filename,
                mime=mime,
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

    Sama dengan `kft-calc ui confinement`."""
    from kft_calc.launcher import launch_ui

    raise SystemExit(launch_ui("confinement"))


if __name__ == "__main__":
    main()
