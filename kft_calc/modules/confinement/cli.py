"""
CLI interface untuk modul confinement pier bundar.

Entry point: confinement-cli

Mode:
    1. Single: confinement-cli --fc 30 --fyh 420 --D 1500
               --cover 50 --d-sp 22 --output K1_P1
    2. Batch:  confinement-cli batch --input data.csv
               --output-dir ./laporan/
    3. Template: confinement-cli batch --generate-template
"""

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.confinement.core import (
    ConfinementInput,
    calculate_metrics,
)
from kft_calc.modules.confinement.figures import fig_input_confinement
from kft_calc.shared.renderer import render_report

logger = logging.getLogger(__name__)

app = typer.Typer(
    name="confinement-cli",
    help="Perhitungan tulangan confinement pier bundar - AASHTO LRFD",
    no_args_is_help=True,
)

# Path ke report template
REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"


def _build_report_context(
    inputs: ConfinementInput,
    result,
    header_info: dict,
) -> dict:
    """Gabungkan input, output, dan header menjadi context untuk Jinja2."""
    ctx = inputs.model_dump()
    ctx.update(result.model_dump())
    ctx.update(header_info)

    # Format angka besar untuk display
    ctx["Ag_fmt"] = f"{result.Ag:.0f}"
    ctx["Ac_fmt"] = f"{result.Ac:.0f}"

    # Gambar notasi input (SVG, aman untuk Typst bytes)
    ctx["fig_notation"] = fig_input_confinement(
        inputs.D, inputs.cover, inputs.d_sp)
    return ctx


def _print_results(result, element_id: str) -> None:
    """Print ringkasan hasil ke stdout."""
    typer.echo("=" * 60)
    typer.echo(f"  HASIL PERHITUNGAN CONFINEMENT - {element_id}")
    typer.echo("=" * 60)
    typer.echo(f"  Diameter inti (dc)         : {result.dc:.1f} mm")
    typer.echo(f"  Luas kotor (Ag)            : {result.Ag:.0f} mm2")
    typer.echo(f"  Luas inti (Ac)             : {result.Ac:.0f} mm2")
    typer.echo(f"  rho_s1 (Eq. 5.11.4.1.4-1) : {result.rho_s1:.5f}")
    typer.echo(f"  rho_s2 (Eq. 5.6.4.6-1)    : {result.rho_s2:.5f}")
    typer.echo(f"  rho_s,req (governing)      : {result.rho_s_req:.5f}")
    typer.echo(f"  Asp                        : {result.Asp:.1f} mm2")
    typer.echo(f"  s_req                      : {result.s_req:.1f} mm")
    typer.echo(f"  s_max                      : {result.s_max:.1f} mm")
    typer.echo(f"  s_design                   : {result.s_design:.1f} mm")
    typer.echo(f"  Governing Equation         : {result.governing_eq}")
    typer.echo(f"  Status                     : {result.status}")
    typer.echo("=" * 60)


@app.command()
def calculate(
    fc: Annotated[float, typer.Option(help="Kuat tekan beton f'c (MPa)")],
    fyh: Annotated[
        float, typer.Option(help="Tegangan leleh tulangan transversal (MPa)")
    ],
    d: Annotated[float, typer.Option("--D", help="Diameter kolom bundar (mm)")],
    cover: Annotated[float, typer.Option(help="Selimut beton (mm)")],
    d_sp: Annotated[
        float, typer.Option("--d-sp", help="Diameter tulangan spiral (mm)")
    ],
    output: Annotated[
        str, typer.Option(help="ID elemen untuk nama file output")
    ] = "PIER",
    fmt: Annotated[
        OutputFormat, typer.Option("--format", help="Format output: pdf atau typ")
    ] = OutputFormat.PDF,
    client: Annotated[str, typer.Option(help="Nama klien")] = "Client",
    project: Annotated[str, typer.Option(help="Nama proyek")] = "Project",
    project_number: Annotated[
        str, typer.Option("--project-number", help="Nomor proyek")
    ] = "0001",
    job: Annotated[str, typer.Option(help="Nomor pekerjaan")] = "001",
    version: Annotated[str, typer.Option(help="Versi dokumen")] = "V1",
    engineer: Annotated[str, typer.Option(help="Nama engineer")] = "KFT",
    checked_by: Annotated[
        str, typer.Option("--checked-by", help="Nama pemeriksa")
    ] = "AD",
    reviewer: Annotated[str, typer.Option(help="Nama reviewer")] = "AD",
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Tampilkan log detail")
    ] = False,
) -> None:
    """Kalkulasi confinement untuk satu elemen pier bundar."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        stream=sys.stderr,
    )

    # Validasi input
    try:
        inputs = ConfinementInput(fc=fc, fyh=fyh, D=d, cover=cover, d_sp=d_sp)
    except ValidationError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1)

    # Kalkulasi
    result = calculate_metrics(inputs)
    _print_results(result, output)

    # Cek NaN/Inf
    if not all(
        isinstance(getattr(result, f), str)
        or __import__("math").isfinite(getattr(result, f))
        for f in result.model_fields
    ):
        typer.echo("ERROR: Hasil kalkulasi mengandung NaN atau Inf.", err=True)
        raise typer.Exit(code=5)

    # Generate laporan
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
        report_bytes = render_report(REPORT_TEMPLATE, context, fmt)
    except Exception as e:
        typer.echo(f"ERROR kompilasi Typst: {e}", err=True)
        raise typer.Exit(code=4)

    output_filename = build_output_filename("confinement", output, fmt)
    Path(output_filename).write_bytes(report_bytes)
    typer.echo(f"\n[OK] Laporan disimpan: {output_filename}")


@app.command()
def batch(
    generate_template: Annotated[
        bool, typer.Option("--generate-template", help="Generate CSV template kosong")
    ] = False,
    input_file: Annotated[
        Path | None, typer.Option("--input", help="Path ke file CSV input")
    ] = None,
    output_dir: Annotated[
        Path, typer.Option("--output-dir", help="Direktori output")
    ] = Path("."),
    fmt: Annotated[
        OutputFormat, typer.Option("--format", help="Format output: pdf atau typ")
    ] = OutputFormat.PDF,
    client: Annotated[str, typer.Option(help="Nama klien")] = "Client",
    project: Annotated[str, typer.Option(help="Nama proyek")] = "Project",
    project_number: Annotated[str, typer.Option("--project-number")] = "0001",
    job: Annotated[str, typer.Option(help="Nomor pekerjaan")] = "001",
    version: Annotated[str, typer.Option(help="Versi dokumen")] = "V1",
    engineer: Annotated[str, typer.Option(help="Nama engineer")] = "KFT",
    checked_by: Annotated[str, typer.Option("--checked-by")] = "AD",
    reviewer: Annotated[str, typer.Option(help="Nama reviewer")] = "AD",
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Batch processing dari file CSV."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        stream=sys.stderr,
    )

    if generate_template:
        import pandas as pd

        fields = list(ConfinementInput.model_fields.keys())
        template_df = pd.DataFrame(columns=["element_id"] + fields)
        template_name = "template_confinement.csv"
        template_df.to_csv(template_name, index=False)
        typer.echo(f"[OK] Template CSV disimpan: {template_name}")
        typer.echo(f"   Kolom: element_id, {', '.join(fields)}")
        return

    if input_file is None:
        typer.echo(
            "ERROR: Gunakan --input <file.csv> atau --generate-template", err=True
        )
        raise typer.Exit(code=2)

    if not input_file.exists():
        typer.echo(f"ERROR: File tidak ditemukan: {input_file}", err=True)
        raise typer.Exit(code=2)

    import pandas as pd

    try:
        df = pd.read_csv(input_file)
    except Exception as e:
        typer.echo(f"ERROR membaca CSV: {e}", err=True)
        raise typer.Exit(code=3)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Log file untuk error
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    error_log_path = output_dir / f"batch_errors_{timestamp}.log"
    errors: list[str] = []
    success_count = 0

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

    for idx, row in df.iterrows():
        element_id = str(row.get("element_id", f"ROW_{idx}"))
        try:
            inputs = ConfinementInput(
                fc=float(row["fc"]),
                fyh=float(row["fyh"]),
                D=float(row["D"]),
                cover=float(row["cover"]),
                d_sp=float(row["d_sp"]),
            )
            result = calculate_metrics(inputs)
            context = _build_report_context(inputs, result, header_info)
            report_bytes = render_report(REPORT_TEMPLATE, context, fmt)

            out_name = build_output_filename("confinement", element_id, fmt)
            (output_dir / out_name).write_bytes(report_bytes)
            success_count += 1
            typer.echo(f"  [OK] [{idx + 1}/{len(df)}] {out_name}")

        except (ValidationError, KeyError, ValueError) as e:
            error_msg = f"Baris {idx + 1} ({element_id}): {e}"
            errors.append(error_msg)
            typer.echo(f"  [FAIL] [{idx + 1}/{len(df)}] {element_id}: {e}", err=True)
            continue
        except Exception as e:
            error_msg = f"Baris {idx + 1} ({element_id}): Kompilasi gagal - {e}"
            errors.append(error_msg)
            typer.echo(f"  [FAIL] [{idx + 1}/{len(df)}] {element_id}: {e}", err=True)
            continue

    typer.echo(f"\n{'=' * 40}")
    typer.echo(f"Selesai: {success_count} berhasil, {len(errors)} gagal")

    if errors:
        error_log_path.write_text("\n".join(errors), encoding="utf-8")
        typer.echo(f"Log error: {error_log_path}")
        raise typer.Exit(code=3)


def main() -> None:
    """Entry point untuk confinement-cli."""
    app()


if __name__ == "__main__":
    main()
