"""
Lembar gambar batch box girder: setiap plot batch di satu halaman A4 landscape
bergaya gambar teknik (bingkai, panel samping, kop gambar di kanan bawah).

Tidak ada kalkulasi rekayasa di sini; plot berasal dari pembuat plot yang sudah
ada (batch_figures, batch_spaghetti) dan tabel dari hasil `run_batch`.
"""

from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pandas as pd

from kft_calc import OutputFormat
from kft_calc.modules.box_girder.batch import ZONE_LABEL, BatchResult
from kft_calc.modules.box_girder.batch_figures import (
    CAP_KINDS,
    build_batch_figures,
    build_capacity_figures,
)
from kft_calc.modules.box_girder.batch_output import (
    CAP_BASIS,
    _settings_rows,
    default_header,
)
from kft_calc.modules.box_girder.batch_spaghetti import (
    build_ratio_figures,
    build_spaghetti_figures,
    build_zone_spaghetti,
    demand_ratio,
)
from kft_calc.shared.renderer import render_report

SHEETS_TEMPLATE = Path(__file__).resolve().parent / "batch_sheets.typ"
MAX_BAD_ROWS = 14
OK_STATUS = {"OK", "tidak perlu", "tidak dihitung"}

SHEET_DEFAULTS = {
    "status_text": "",  # opsional; kosong = baris status tidak ditampilkan
    "drawing_prefix": "BG",
    "revision": "0",
}

KIND_NAME = {"M": "MOMEN", "V": "GESER", "T": "TORSI"}
KIND_CAUSE = {"M": "M_u > φM_n", "V": "V_u > φV_n", "T": "T_u > φT_n"}
KIND_CLAUSE = {
    "M": "Lentur 5.6.3 (φ 5.5.4.2); A_s minimum 5.6.3.3.",
    "V": "Geser 5.7.3 (umum) / 5.12.5.3.8 (segmental); V_n,maks 5.7.3.3.",
    "T": "Torsi 5.7.3.6 / 5.12.5.3.8; T_u <= 0.25 φT_cr boleh diabaikan (5.7.2.1).",
}
ZONE_NOTE = ("Spasi minimum longitudinal d + max(1,5d; 38 mm) 5.10.3.1.2; "
             "bundle d = √2 D (5.10.3.1.5). A_l torsi 5.7.3.6.3; A_t 5.7.3.6.2.")


def _version() -> str:
    """Versi paket; dari pyproject.toml bila berjalan dari repo (metadata
    instalasi editable bisa tertinggal)."""
    pyproject = Path(__file__).resolve().parents[3] / "pyproject.toml"
    if pyproject.exists():
        m = re.search(r'^version\s*=\s*"([^"]+)"',
                      pyproject.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    try:
        return version("kft-calc")
    except PackageNotFoundError:
        return "dev"


def sheet_header(**kw) -> dict:
    """Header laporan + isian kop gambar (status, prefiks nomor, revisi)."""
    h = default_header()
    h.update(SHEET_DEFAULTS)
    h.update({k: v for k, v in kw.items() if v is not None})
    return h


def _clip(rows: list[dict]) -> tuple[list[dict], int]:
    return rows[:MAX_BAD_ROWS], max(len(rows) - MAX_BAD_ROWS, 0)


def zone_bad_rows(env: pd.DataFrame, zone: str) -> list[dict]:
    """Baris envelope bagian `zone` berstatus tidak OK (station, section, sebab)."""
    if env is None or env.empty:
        return []
    z = env[(env.zone == zone) & ~env.status.astype(str).isin(OK_STATUS)]
    z = z.sort_values(["station", "elem", "part"])
    return [{"sta": f"{r.station:g}", "section": f"{r.elem} {r.part}",
             "load": str(r.load), "status": str(r.status).split(" - ")[0]}
            for r in z.itertuples()]


def cap_bad_rows(runs: pd.DataFrame | None, kind: str) -> list[dict]:
    """Run dengan gaya > tahanan terfaktor untuk M/V/T (satu baris per section,
    kombinasi dengan rasio terbesar)."""
    _, dk, ck, _ = CAP_KINDS[kind]
    if runs is None or runs.empty or dk not in runs or ck not in runs:
        return []
    df = runs.dropna(subset=[dk, ck]).copy()
    if df.empty:
        return []
    df["ratio"] = demand_ratio(df, kind)
    df = df[df.ratio > 1.0 + 1e-9]
    if df.empty:
        return []
    df = (df.sort_values("ratio", ascending=False)
          .drop_duplicates(["station", "elem", "part"])
          .sort_values(["station", "elem", "part"]))
    return [{"sta": f"{r.station:g}", "section": f"{r.elem} {r.part}",
             "load": str(r.load),
             "status": f"{KIND_CAUSE[kind]} ({r.ratio:.2f})"}
            for r in df.itertuples()]


def _sheet(title: str, subtitle: str, svg: str, bad: list[dict],
           notes: list[str]) -> dict:
    rows, more = _clip(bad)
    return {"title": title, "subtitle": subtitle, "svg": svg, "bad_rows": rows,
            "n_bad": len(bad), "more": more, "notes": notes}


def build_sheets(res: BatchResult, basis: str = "design") -> list[dict]:
    """Daftar lembar: per bagian, spaghetti per bagian, gaya vs tahanan,
    rasio, spaghetti gaya."""
    stations = [s.station for s in res.sections]
    n_loads = res.runs.load.nunique() if not res.runs.empty else 0
    mode = res.settings.bar_mode.value
    panel = "diameter hasil" if mode == "spacing" else "spasi hasil"
    cap_runs = (res.installed if basis == "installed" and res.installed is not None
                else res.runs)
    how = "tulangan terpasang" if cap_runs is res.installed else "desain per kombinasi"
    sheets = []

    for zone, svg in build_batch_figures(res.envelope, mode, stations).items():
        sheets.append(_sheet(
            f"BOX GIRDER — {ZONE_LABEL[zone].upper()}",
            f"Kebutuhan envelope dan penulangan per station ({n_loads} kombinasi)",
            svg, zone_bad_rows(res.envelope, zone),
            ["Biru tua: kebutuhan envelope (maks. section I/J); merah: "
             f"terpasang; panel bawah: {panel}.",
             "Lingkaran ungu: status tidak OK (sebab di tabel); belah ketupat "
             "oranye: V_n,maks terlampaui.", ZONE_NOTE]))

    for zone, svg in build_zone_spaghetti(res.detail, res.envelope,
                                          stations).items():
        sheets.append(_sheet(
            f"SPAGHETTI — {ZONE_LABEL[zone].upper()}",
            "Kebutuhan tulangan tiap kombinasi beban sepanjang station",
            svg, zone_bad_rows(res.envelope, zone),
            ["Garis tipis: kebutuhan tiap kombinasi (biru; oranye = kombinasi "
             "gempa E); merah: terpasang (envelope).", ZONE_NOTE]))

    for k, svg in build_capacity_figures(cap_runs).items():
        sheets.append(_sheet(
            f"{KIND_NAME[k]} — GAYA vs TAHANAN TERFAKTOR",
            f"Kombinasi penentu per station; tahanan {how}",
            svg, cap_bad_rows(cap_runs, k),
            ["Biru tua: gaya kombinasi penentu; merah: tahanan terfaktor; "
             "lingkaran ungu: gaya > tahanan.",
             *(["Sumbu momen dibalik (negatif di atas); M_u+ dan M_u− dicari "
                "terpisah."] if k == "M" else []), KIND_CLAUSE[k]]))

    for k, svg in build_ratio_figures(cap_runs, basis).items():
        sheets.append(_sheet(
            f"{KIND_NAME[k]} — RASIO GAYA / TAHANAN",
            f"Rasio tiap kombinasi beban; tahanan {how}",
            svg, cap_bad_rows(cap_runs, k),
            ["Garis tipis biru: rasio tiap kombinasi (oranye = gempa E); biru "
             "tua: rasio maksimum; merah: batas 1,0; ungu: rasio > 1.",
             KIND_CLAUSE[k]]))

    for k, svg in build_spaghetti_figures(cap_runs, basis).items():
        sheets.append(_sheet(
            f"{KIND_NAME[k]} — SPAGHETTI GAYA TERFAKTOR",
            f"Gaya tiap kombinasi beban; tahanan {how}",
            svg, cap_bad_rows(cap_runs, k),
            ["Garis tipis: gaya tiap kombinasi; merah tegas / putus-putus: "
             "tahanan maksimum / minimum; hitam: kombinasi penentu.",
             KIND_CLAUSE[k]]))
    return sheets


def _compact_settings(res: BatchResult) -> list[dict]:
    skip = ("Konvensi", "Tendon f_pe")
    return [r for r in _settings_rows(res)
            if not str(r["Parameter"]).startswith(skip)]


def sheets_context(res: BatchResult, header: dict | None = None,
                   basis: str = "design") -> dict:
    if basis == "installed" and res.installed is None:
        basis = "design"
    h = sheet_header(**(header or {}))
    sheets = build_sheets(res, basis)
    prefix = str(h.get("drawing_prefix") or "BG").strip()
    for i, s in enumerate(sheets, 1):
        s["number"] = f"{prefix}-{i:02d}"
        s["index"] = i
    ctx = dict(h)
    ctx.update({
        "sheets": sheets,
        "n_sheets": len(sheets),
        "settings": _compact_settings(res),
        "basis_label": CAP_BASIS[basis],
        "kft_version": _version(),
        "n_runs": len(res.runs),
        "n_sections": len(res.sections),
    })
    return ctx


def sheets_pdf(res: BatchResult, header: dict | None = None,
               basis: str = "design",
               fmt: OutputFormat = OutputFormat.PDF) -> bytes:
    """PDF (atau sumber .typ) lembar gambar semua plot batch."""
    return render_report(SHEETS_TEMPLATE, sheets_context(res, header, basis), fmt)
