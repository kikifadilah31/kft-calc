"""
Peluncur antarmuka Streamlit tiap modul (`kft-calc ui <modul>`).

Server berjalan lokal (localhost) tanpa koneksi internet: Streamlit menyajikan
halaman dari paket yang terpasang, statistik pemakaian dimatikan, dan laporan
PDF dikompilasi oleh paket Python `typst`.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from kft_calc import PACKAGE_ROOT

# nama perintah -> (folder modul, judul)
UI_MODULES: dict[str, tuple[str, str]] = {
    "confinement": ("confinement", "Confinement pier bundar"),
    "punching-shear": ("punching_shear", "Punching shear pilecap"),
    "box-girder": ("box_girder", "Kapasitas penampang box girder"),
}

STREAMLIT_HINT = """\
Paket 'streamlit' tidak ditemukan di lingkungan Python ini.
Pasang ulang kft-calc, misalnya:
  uv tool install --force "kft-calc @ <URL arsip zip repo>"
atau dari clone lokal:
  uv sync
"""


def ui_script(module: str) -> Path:
    """Path file ui.py modul."""
    if module not in UI_MODULES:
        raise ValueError(f"Modul tidak dikenal: {module}. "
                         f"Pilihan: {', '.join(UI_MODULES)}")
    return PACKAGE_ROOT / "modules" / UI_MODULES[module][0] / "ui.py"


def ui_command(module: str, port: int | None = None) -> list[str]:
    """Perintah untuk menjalankan server Streamlit modul."""
    cmd = [sys.executable, "-m", "streamlit", "run", str(ui_script(module)),
           "--browser.gatherUsageStats=false"]
    if port:
        cmd += ["--server.port", str(port)]
    return cmd


def launch_ui(module: str, port: int | None = None) -> int:
    """Jalankan server Streamlit modul (memblokir sampai dihentikan)."""
    if importlib.util.find_spec("streamlit") is None:
        print(STREAMLIT_HINT)
        return 1
    title = UI_MODULES[module][1] if module in UI_MODULES else module
    print("=" * 60)
    print(f"KFT-CALC - {title.upper()}")
    print("=" * 60)
    print("Aplikasi berjalan lokal di browser (tanpa internet).")
    print("Tutup jendela ini atau tekan Ctrl+C untuk menghentikan server.")
    print()
    try:
        return subprocess.run(ui_command(module, port)).returncode
    except KeyboardInterrupt:
        return 0
