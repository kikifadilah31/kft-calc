"""
Perintah tunggal `kft-calc`.

    kft-calc ui box-girder          antarmuka box girder di browser
    kft-calc ui confinement         antarmuka confinement
    kft-calc ui punching-shear      antarmuka punching shear
    kft-calc confinement ...        CLI confinement (calculate / batch)
    kft-calc punching-shear ...     CLI punching shear (calculate / batch)
    kft-calc version                versi terpasang

Output CLI hanya ASCII (kompatibel konsol Windows cp1252).
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

import typer

from kft_calc.launcher import UI_MODULES, launch_ui
from kft_calc.modules.confinement.cli import app as confinement_app
from kft_calc.modules.punching_shear.cli import app as punching_app

app = typer.Typer(
    name="kft-calc",
    help="KFT Calc - perhitungan struktur beton jembatan (AASHTO LRFD) "
         "dengan laporan PDF. Berjalan lokal di PC.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(confinement_app, name="confinement",
              help="Confinement pier bundar (calculate / batch).")
app.add_typer(punching_app, name="punching-shear",
              help="Punching shear pilecap (calculate / batch).")


def installed_version() -> str:
    try:
        return version("kft-calc")
    except PackageNotFoundError:
        return "dev"


@app.command()
def ui(
    module: str = typer.Argument(
        ..., help=f"Modul: {', '.join(UI_MODULES)}",
    ),
    port: int = typer.Option(None, "--port", help="Port server lokal"),
    browser: bool = typer.Option(
        False, "--browser",
        help="Box girder: buka di tab browser, bukan jendela desktop"),
) -> None:
    """Buka antarmuka modul (lokal, tanpa internet)."""
    if module not in UI_MODULES:
        typer.echo(f"[ERROR] Modul tidak dikenal: {module}. "
                   f"Pilihan: {', '.join(UI_MODULES)}")
        raise typer.Exit(2)
    raise typer.Exit(launch_ui(module, port, browser))


@app.command(name="version")
def version_cmd() -> None:
    """Tampilkan versi kft-calc yang terpasang."""
    typer.echo(f"kft-calc {installed_version()}")


def main() -> None:
    """Entry point `kft-calc`."""
    app()


if __name__ == "__main__":
    main()
