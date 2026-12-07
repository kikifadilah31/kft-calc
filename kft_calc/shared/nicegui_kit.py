"""
Komponen bersama UI NiceGUI: isian ber-help, unduh/simpan file, progres.

Dipakai modul yang UI-nya NiceGUI (box girder). Tidak ada kalkulasi di sini.
"""

from __future__ import annotations

import threading
from pathlib import Path

from nicegui import app, ui

CSS = """
body { background: #f3f5f8; }
.body--dark { background: #0f1720; }
.kc-card { border-radius: 10px; }
.kc-section { font-size: 0.72rem; letter-spacing: .08em; text-transform: uppercase;
              color: #5b6b7f; font-weight: 600; margin: 6px 0 2px; }
.kc-svg svg { width: 100%; height: auto; max-width: 1200px;
              display: block; margin: 0 auto; }
.kc-metric .val { font-size: 1.6rem; font-weight: 700; line-height: 1.1; }
.kc-title { font-size: 1rem; font-weight: 600; }
"""
COLORS = {"primary": "#1f5f99", "secondary": "#12263a", "accent": "#f2a900"}


def setup_theme() -> None:
    ui.add_css(CSS)
    ui.colors(**COLORS)


def _tip(w, help_text: str | None):
    if help_text:
        w.tooltip(help_text)
    return w


def num(target: dict, key: str, label: str, step=None, fmt=None, help_text=None,
        minimum=None, maximum=None):
    """ui.number terikat ke target[key] (dense, outlined, lebar penuh)."""
    w = ui.number(label, step=step, format=fmt, min=minimum, max=maximum)
    w.bind_value(target, key).props("dense outlined").classes("w-full")
    return _tip(w, help_text)


def text(target: dict, key: str, label: str, help_text=None):
    w = ui.input(label).bind_value(target, key).props("dense outlined").classes(
        "w-full")
    return _tip(w, help_text)


def check(target: dict, key: str, label: str, help_text=None):
    return _tip(ui.checkbox(label).bind_value(target, key).props("dense"), help_text)


def select(target: dict, key: str, options, label: str, help_text=None,
           multiple: bool = False):
    w = ui.select(options, label=label, multiple=multiple).bind_value(
        target, key).props(
        "dense outlined options-dense").classes("w-full")
    return _tip(w, help_text)


def section(title: str) -> None:
    ui.label(title).classes("kc-section")


def metric(label: str, value: str, ok: bool | None = None, sub: str = ""):
    color = {True: "text-positive", False: "text-negative", None: ""}[ok]
    with ui.card().classes("kc-card kc-metric grow p-3"):
        ui.label(label).classes("text-xs text-grey-7")
        ui.label(value).classes(f"val {color}")
        if sub:
            ui.label(sub).classes("text-xs text-grey-6")


def svg(content: str):
    """Gambar SVG (dari modul figures) selebar wadah."""
    return ui.html(content, sanitize=False).classes("kc-svg w-full")


def is_native() -> bool:
    return app.native.main_window is not None


async def save_bytes(data: bytes, filename: str) -> str | None:
    """Simpan file hasil: dialog 'Simpan sebagai' (jendela desktop) atau unduhan
    browser. Kembalikan path/nama file, None bila dibatalkan."""
    if is_native():
        import webview

        picked = await app.native.main_window.create_file_dialog(
            webview.FileDialog.SAVE, save_filename=filename)
        if not picked:
            return None
        path = Path(picked if isinstance(picked, str) else picked[0])
        try:
            path.write_bytes(data)
        except OSError as e:
            ui.notify(f"Gagal menyimpan: {e}", type="negative", multi_line=True)
            return None
        ui.notify(f"Tersimpan: {path}", type="positive")
        return str(path)
    ui.download.content(data, filename)
    return filename


class Progress:
    """Progres pekerjaan di thread lain: callback (i, n, label) aman dari thread,
    ditampilkan oleh timer di UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.value, self.text = 0.0, ""

    def __call__(self, i: int, n: int, label: str = "") -> None:
        with self._lock:
            self.value = i / n if n else 0.0
            self.text = f"{i}/{n}  {label}"

    def snapshot(self) -> tuple[float, str]:
        with self._lock:
            return self.value, self.text


def progress_bar(prog: Progress):
    """Bar + teks yang mengikuti Progress; panggil .delete() bila selesai."""
    box = ui.column().classes("w-full gap-1")
    with box:
        bar = ui.linear_progress(value=0, show_value=False).props("rounded size=10px")
        lab = ui.label("Menyiapkan...").classes("text-xs text-grey-7")

        def tick():
            v, t = prog.snapshot()
            bar.set_value(v)
            if t:
                lab.set_text(t)

        ui.timer(0.25, tick)  # ikut terhapus bersama box
    return box
