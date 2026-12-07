"""
Peluncur antarmuka tiap modul (`kft-calc ui <modul>`).

Semua berjalan lokal (localhost) tanpa koneksi internet; laporan PDF
dikompilasi oleh paket Python `typst`.
- Box girder: aplikasi NiceGUI, bawaan jendela desktop (`--browser` = tab).
- Modul lain: server Streamlit (statistik pemakaian dimatikan).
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

# modul yang UI-nya NiceGUI (dijalankan sebagai `python -m <modul>.ui`)
NICEGUI_MODULES = {"box-girder"}

MISSING_HINT = """\
Paket '{pkg}' tidak ditemukan di lingkungan Python ini.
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


def ui_command(module: str, port: int | None = None,
               browser: bool = False) -> list[str]:
    """Perintah untuk menjalankan UI modul."""
    if module in NICEGUI_MODULES:
        cmd = [sys.executable, "-m",
               f"kft_calc.modules.{UI_MODULES[module][0]}.ui"]
        if browser:
            cmd.append("--browser")
        if port:
            cmd += ["--port", str(port)]
        return cmd
    cmd = [sys.executable, "-m", "streamlit", "run", str(ui_script(module)),
           "--browser.gatherUsageStats=false"]
    if port:
        cmd += ["--server.port", str(port)]
    return cmd


def launch_ui(module: str, port: int | None = None, browser: bool = False) -> int:
    """Jalankan UI modul (memblokir sampai jendela/server ditutup)."""
    pkg = "nicegui" if module in NICEGUI_MODULES else "streamlit"
    if importlib.util.find_spec(pkg) is None:
        print(MISSING_HINT.format(pkg=pkg))
        return 1
    title = UI_MODULES[module][1] if module in UI_MODULES else module
    print("=" * 60)
    print(f"KFT-CALC - {title.upper()}")
    print("=" * 60)
    if module in NICEGUI_MODULES and not browser:
        print("Aplikasi terbuka di jendela tersendiri (lokal, tanpa internet).")
        print("Tutup jendela aplikasi untuk keluar.")
    else:
        print("Aplikasi berjalan lokal di browser (tanpa internet).")
        print("Tutup jendela ini atau tekan Ctrl+C untuk menghentikan server.")
    print()
    try:
        return subprocess.run(ui_command(module, port, browser)).returncode
    except KeyboardInterrupt:
        return 0
