"""
CLI interface untuk modul punching shear pilecap.

Entry point: punching-shear-cli

Mode:
    1. Single: punching-shear-cli calculate --P-u 12100
               --fc 35 --D 1800 --t 3000 --a-1 2597 --a-2 2597
    2. Batch:  punching-shear-cli batch --input data.csv
               --output-dir ./laporan/
    3. Template: punching-shear-cli batch --generate-template
"""

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from kft_calc import OutputFormat, build_output_filename
from kft_calc.modules.punching_shear.core import (
    PilePosition,
    PunchingShearInput,
    calculate_punching_shear,
)
from kft_calc.modules.punching_shear.figures import fig_input_punching
from kft_calc.shared.renderer import render_report

logger = logging.getLogger(__name__)

app = typer.Typer(
    name="punching-shear-cli",
    help="Perhitungan punching shear pilecap - AASHTO LRFD 2020",
    no_args_is_help=True,
)

REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"


def _build_report_context(
    inputs: PunchingShearInput,
    result,
    header_info: dict,
) -> dict:
    """Gabungkan input, output, dan header menjadi context untuk Jinja2."""
    ctx = inputs.model_dump()
    ctx.update(result.model_dump())
    ctx.update(header_info)

    # Format angka besar untuk display
    ctx["A_fmt"] = f"{result.A:.0f}"
    ctx["a_1_fmt"] = f"{result.a_1:.1f}"
    ctx["a_2_fmt"] = f"{result.a_2:.1f}"

    # Gambar notasi input (SVG, aman untuk Typst bytes)
    ctx["fig_notation"] = fig_input_punching(
        inputs.D, inputs.t, inputs.cover, inputs.a_1, inputs.a_2,
        inputs.pile_position)
    return ctx


def _print_results(result, element_id: str) -> None:
    """Print ringkasan hasil ke stdout."""
    typer.echo("=" * 60)
    typer.echo(f"  HASIL PUNCHING SHEAR PILECAP - {element_id}")
    typer.echo("=" * 60)
    typer.echo(f"  Pile Area (A)              : {result.A:.0f} mm2")
    typer.echo(f"  Equiv. width (c_1)         : {result.c_1:.1f} mm")
    typer.echo(f"  Equiv. width (c_2)         : {result.c_2:.1f} mm")
    typer.echo(f"  Effective depth (d_v)      : {result.d_v:.1f} mm")
    typer.echo(f"  a_1                        : {result.a_1:.1f} mm")
    typer.echo(f"  a_2                        : {result.a_2:.1f} mm")
    bo_note = " (override)" if result.b_o_is_override else ""
    typer.echo(f"  b_o{bo_note:21s}: {result.b_o:.1f} mm")
    typer.echo(f"  beta_c                     : {result.beta_c:.4f}")
    typer.echo(f"  V_n1  (Eq. 5.12.8.6.3-1)  : {result.V_n1:.1f} kN")
    typer.echo(f"  V_n_max                    : {result.V_n_max:.1f} kN")
    typer.echo(f"  V_n (governing)            : {result.V_n:.1f} kN")
    typer.echo(f"  V_r = phi*V_n              : {result.V_r:.1f} kN")
    typer.echo(f"  Utilization Ratio          : {result.utilization_ratio:.4f}")
    typer.echo(f"  Pile Position              : {result.pile_position}")
    typer.echo(f"  Status                     : {result.status}")
    typer.echo("=" * 60)


@app.command()
def calculate(
    p_u: Annotated[float, typer.Option("--P-u", help="Beban aksial terfaktor (kN)")],
    fc: Annotated[float, typer.Option(help="Kuat tekan beton f'c (MPa)")],
    d: Annotated[float, typer.Option("--D", help="Diameter tiang (mm)")],
    t: Annotated[float, typer.Option(help="Tebal pilecap (mm)")],
    a_1: Annotated[
        float, typer.Option("--a-1", help="Jarak tepi pile ke tepi pilecap arah 1 (mm)")
    ],
    a_2: Annotated[
        float, typer.Option("--a-2", help="Jarak tepi pile ke tepi pilecap arah 2 (mm)")
    ],
    cover: Annotated[float, typer.Option(help="Selimut beton (mm)")] = 50.0,
    position: Annotated[
        PilePosition,
        typer.Option("--position", help="Posisi tiang: corner, edge, inner"),
    ] = PilePosition.CORNER,
    bo_override: Annotated[
        float | None,
        typer.Option("--bo-override", help="Override manual b_o (mm)"),
    ] = None,
    output: Annotated[
        str, typer.Option(help="ID elemen untuk nama file output")
    ] = "PILECAP",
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
    """Kalkulasi punching shear untuk satu elemen pilecap."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        stream=sys.stderr,
    )

    try:
        inputs = PunchingShearInput(
            P_u=p_u,
            fc=fc,
            D=d,
            t=t,
            cover=cover,
            a_1=a_1,
            a_2=a_2,
            pile_position=position,
            b_o_override=bo_override,
        )
    except ValidationError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1)

    result = calculate_punching_shear(inputs)
    _print_results(result, output)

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

    output_filename = build_output_filename("punching_shear", output, fmt)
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

        cols = [
            "element_id",
            "P_u",
            "fc",
            "D",
            "t",
            "cover",
            "a_1",
            "a_2",
            "pile_position",
            "b_o_override",
        ]
        template_df = pd.DataFrame(columns=cols)
        template_name = "template_punching_shear.csv"
        template_df.to_csv(template_name, index=False)
        typer.echo(f"[OK] Template CSV disimpan: {template_name}")
        typer.echo(f"   Kolom: {', '.join(cols)}")
        return

    if input_file is None:
        typer.echo(
            "ERROR: Gunakan --input <file.csv> atau --generate-template",
            err=True,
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
            bo_val = row.get("b_o_override")
            bo_override = (
                float(bo_val)
                if bo_val is not None and str(bo_val).strip() != ""
                else None
            )

            pos_val = str(row.get("pile_position", "corner")).strip().lower()
            pile_pos = PilePosition(pos_val)

            inputs = PunchingShearInput(
                P_u=float(row["P_u"]),
                fc=float(row["fc"]),
                D=float(row["D"]),
                t=float(row["t"]),
                cover=float(row.get("cover", 50)),
                a_1=float(row["a_1"]),
                a_2=float(row["a_2"]),
                pile_position=pile_pos,
                b_o_override=bo_override,
            )
            result = calculate_punching_shear(inputs)
            context = _build_report_context(inputs, result, header_info)
            report_bytes = render_report(REPORT_TEMPLATE, context, fmt)

            out_name = build_output_filename("punching_shear", element_id, fmt)
            (output_dir / out_name).write_bytes(report_bytes)
            success_count += 1
            typer.echo(f"  [OK] [{idx + 1}/{len(df)}] {out_name}")

        except (ValidationError, KeyError, ValueError) as e:
            error_msg = f"Baris {idx + 1} ({element_id}): {e}"
            errors.append(error_msg)
            typer.echo(
                f"  [FAIL] [{idx + 1}/{len(df)}] {element_id}: {e}",
                err=True,
            )
            continue
        except Exception as e:
            error_msg = f"Baris {idx + 1} ({element_id}): Kompilasi gagal - {e}"
            errors.append(error_msg)
            typer.echo(
                f"  [FAIL] [{idx + 1}/{len(df)}] {element_id}: {e}",
                err=True,
            )
            continue

    typer.echo(f"\n{'=' * 40}")
    typer.echo(f"Selesai: {success_count} berhasil, {len(errors)} gagal")

    if errors:
        error_log_path.write_text("\n".join(errors), encoding="utf-8")
        typer.echo(f"Log error: {error_log_path}")
        raise typer.Exit(code=3)


def main() -> None:
    """Entry point untuk punching-shear-cli."""
    app()


if __name__ == "__main__":
    main()
