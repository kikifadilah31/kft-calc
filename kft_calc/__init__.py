"""
reinforcement-calc: Library perhitungan penulangan beton bertulang.

Modul ini mendefinisikan konstanta path global dan utilitas bersama
yang digunakan oleh seluruh modul perhitungan.
"""

from datetime import date
from enum import Enum
from pathlib import Path

PACKAGE_ROOT: Path = Path(__file__).resolve().parent
ASSETS_DIR: Path = PACKAGE_ROOT / "assets"
LOGO_PATH: Path = ASSETS_DIR / "cga_logo.png"
BASE_TEMPLATE: Path = ASSETS_DIR / "template.typ"


class OutputFormat(str, Enum):
    """Format output laporan yang didukung."""

    PDF = "pdf"
    TYP = "typ"


def build_output_filename(
    module_name: str,
    element_id: str,
    fmt: OutputFormat = OutputFormat.PDF,
) -> str:
    """
    Membuat nama file output sesuai konvensi penamaan standar.

    Format: {module_name}_{element_id}_{YYYYMMDD}.{ext}

    Args:
        module_name: Nama modul (snake_case), misal 'confinement'.
        element_id: Identifier elemen dari user, misal 'K1_P1'.
        fmt: Format output (PDF atau TYP). Default: PDF.

    Returns:
        String nama file output.
    """
    today = date.today().strftime("%Y%m%d")
    ext = fmt.value
    return f"{module_name}_{element_id}_{today}.{ext}"
