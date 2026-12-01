"""
Output batch box girder: Excel, PDF ringkasan, dan ZIP laporan PDF rinci.

Tidak ada kalkulasi rekayasa di sini; hanya penyusunan tabel/laporan dari
hasil `run_batch` dan pemanggilan ulang `calculate_box_girder` untuk laporan
rinci section terpilih.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

from kft_calc import OutputFormat
from kft_calc.modules.box_girder.batch import (
    LOW_FPE_POLICIES,
    TRANSVERSE,
    ZONE_LABEL,
    BatchResult,
    SectionData,
    bars_text,
    build_input,
    envelope_wide,
)
from kft_calc.modules.box_girder.batch_figures import (
    build_batch_figures,
    build_capacity_figures,
)
from kft_calc.modules.box_girder.batch_spaghetti import (
    build_ratio_figures,
    build_spaghetti_figures,
    build_zone_spaghetti,
    demand_ratio,
)
from kft_calc.modules.box_girder.context import build_report_context
from kft_calc.modules.box_girder.core import calculate_box_girder
from kft_calc.shared.renderer import render_report

MODULE_DIR = Path(__file__).resolve().parent
REPORT_TEMPLATE = MODULE_DIR / "report.typ"
BATCH_TEMPLATE = MODULE_DIR / "batch_report.typ"
MODE_LABEL = {"spacing": "Input spasi → output diameter",
              "diameter": "Input diameter → output spasi (bulat ke bawah 50 mm)"}


def _settings_rows(res: BatchResult) -> list[dict]:
    st = res.settings
    mode = st.bar_mode.value
    rows = [
        ("Mode penulangan", MODE_LABEL.get(mode, mode)),
        ("f'c (MPa)", st.fc), ("f_y (MPa)", st.fy), ("f_pu (MPa)", st.fpu),
        ("f_py / f_pu", st.fpy_ratio), ("f_pe cadangan (MPa)", st.fpe),
        ("E_p / E_s (MPa)", f"{st.Ep:g} / {st.Es:g}"),
        ("phi lentur maks / phi_v / phi_c",
         f"{st.phi_flexure_max:g} / {st.phi_v:g} / {st.phi_c:g}"),
        ("Prosedur geser", st.shear_procedure.value),
        ("Jenis konstruksi", st.segment_type.value),
        ("d_s = H - offset (mm)", st.d_s_offset),
        ("Selimut / duct (mm)", f"{st.cover:g} / {st.d_duct:g}"),
        ("Tendon f_pe < 0.5 f_pu", LOW_FPE_POLICIES[st.low_fpe]),
    ]
    if mode == "spacing":
        rows += [("Spasi pelat / web / sengkang / A_t (mm)",
                  f"{st.s_slab_bar:g} / {st.s_web_bar:g} / {st.s:g} / {st.s_at:g}")]
    else:
        rows += [("Diameter pelat / web / sengkang / A_t (mm)",
                  f"D{st.D_slab_bar:g} / D{st.D_web_bar:g} / D{st.d_stirrup:g} / "
                  f"D{st.D_at:g}")]
    rows += [("Konvensi", "My+ = momen positif; N tarik +; V_p = 0; "
              "f_cpe = max(0, -rata-rata Sig-xx serat tarik)")]
    return [{"Parameter": k, "Nilai": v} for k, v in rows]


# ─── EXCEL ──────────────────────────────────────────────────────────────────


def to_excel(res: BatchResult) -> bytes:
    """Workbook: Envelope, Envelope (rinci), Ringkasan, Detail, Run, Catatan."""
    buf = io.BytesIO()
    env = res.envelope.copy()
    env["bagian"] = env.zone.map(ZONE_LABEL)
    env["penulangan"] = [bars_text(r.D, r.s, r.n, r.zone, getattr(r, "bundle", 1))
                         for r in env.itertuples()]
    summ = res.summary.copy()
    if not summ.empty:
        summ["penulangan"] = [bars_text(r.D, r.s, r.n, r.zone, getattr(r, "bundle", 1))
                              for r in summ.itertuples()]
    det = res.detail.copy()
    if not det.empty:
        det["bagian"] = det.zone.map(ZONE_LABEL)
    notes = pd.DataFrame(
        [{"Jenis": "Peringatan", "Pesan": w} for w in res.warnings]
        + [{"Jenis": "Error", "Pesan": e} for e in res.errors]
    )
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        envelope_wide(res.envelope).to_excel(xw, sheet_name="Envelope", index=False)
        env[["station", "elem", "part", "bagian", "A_req", "penulangan", "D", "s",
             "n", "A_prov", "status", "load", "n_bad"]].to_excel(
            xw, sheet_name="Envelope rinci", index=False)
        summ.to_excel(xw, sheet_name="Ringkasan", index=False)
        det.to_excel(xw, sheet_name="Detail", index=False)
        res.runs.to_excel(xw, sheet_name="Run", index=False)
        if res.installed is not None:
            res.installed.to_excel(xw, sheet_name="Run terpasang", index=False)
        section_force_table(res, res.runs).to_excel(
            xw, sheet_name="Gaya penentu", index=False)
        if res.installed is not None:
            section_force_table(res, res.installed).to_excel(
                xw, sheet_name="Gaya penentu terpasang", index=False)
        pd.DataFrame(_settings_rows(res)).to_excel(
            xw, sheet_name="Pengaturan", index=False)
        notes.to_excel(xw, sheet_name="Catatan", index=False)
    return buf.getvalue()


# ─── PDF RINGKASAN ──────────────────────────────────────────────────────────


CAP_BASIS = {
    "design": "hasil desain per kombinasi (tiap kombinasi dengan tulangannya sendiri)",
    "installed": "tulangan envelope terpasang (semua kombinasi dihitung ulang)",
}


def summary_context(res: BatchResult, header: dict, basis: str = "design") -> dict:
    wide = envelope_wide(res.envelope)
    zones = [c for c in wide.columns if c not in ("station", "elem", "part")]
    summ = []
    for r in res.summary.itertuples():
        summ.append({
            "bagian": r.bagian, "trans": r.zone in TRANSVERSE,
            "A_req": r.A_req,
            "bars": bars_text(r.D, r.s, r.n, r.zone, getattr(r, "bundle", 1)),
            "station": r.station, "elem": r.elem, "part": r.part, "load": r.load,
            "n_bad": r.n_bad,
        })
    bad_runs = res.runs[res.runs.status != "OK"]
    ctx = {k: header.get(k, "") for k in (
        "client", "project", "project_number", "job", "date", "version",
        "engineer", "checked_by", "reviewer")}
    cap_runs = (res.installed if basis == "installed" and res.installed is not None
                else res.runs)
    stations = [s.station for s in res.sections]
    ctx.update({
        "spag_zone": build_zone_spaghetti(res.detail, res.envelope, stations),
        "spag_cap": build_spaghetti_figures(cap_runs, basis),
        "ratio_cap": build_ratio_figures(cap_runs, basis),
        "mode": MODE_LABEL.get(res.settings.bar_mode.value, ""),
        "mode_key": res.settings.bar_mode.value,
        "settings": _settings_rows(res),
        "n_sections": len(res.sections),
        "n_loads": res.runs.load.nunique() if not res.runs.empty else 0,
        "n_runs": len(res.runs),
        "n_bad": len(bad_runs),
        "summary": summ,
        "zones": zones,
        "rows": wide.to_dict("records"),
        "figs": build_batch_figures(res.envelope, res.settings.bar_mode.value,
                                    [s.station for s in res.sections]),
        "zone_labels": ZONE_LABEL,
        "cap_basis": CAP_BASIS[basis],
        "cap_figs": build_capacity_figures(cap_runs),
        "warnings": res.warnings,
        "errors": res.errors,
        "bad": bad_runs.groupby(["station", "elem", "part"]).load.count()
        .reset_index().rename(columns={"load": "n"}).to_dict("records")
        if not bad_runs.empty else [],
    })
    return ctx


def summary_pdf(res: BatchResult, header: dict,
                fmt: OutputFormat = OutputFormat.PDF, basis: str = "design") -> bytes:
    if basis == "installed" and res.installed is None:
        basis = "design"
    return render_report(BATCH_TEMPLATE, summary_context(res, header, basis), fmt)


# ─── PDF RINCI ──────────────────────────────────────────────────────────────


def section_report(sec: SectionData, force: dict, fcpe: dict | None, res: BatchResult,
                   header: dict) -> bytes:
    """Laporan lengkap (report.typ) satu section pada satu kombinasi."""
    inp = build_input(sec, force, fcpe, res.settings)
    out = calculate_box_girder(inp)
    info = dict(header)
    info.update({"station": f"{sec.station:g}", "elem": str(sec.elem),
                 "part": sec.part})
    ctx = build_report_context(inp, out, info,
                               f"STA{sec.station:g}-{sec.part}-{force['load']}")
    return render_report(REPORT_TEMPLATE, ctx, OutputFormat.PDF)


def critical_cases(res: BatchResult) -> list[tuple[tuple[int, str], str]]:
    """(section, kombinasi) penentu tiap bagian di seluruh stationing, unik."""
    seen, out = set(), []
    for r in res.summary.itertuples():
        case = ((int(r.elem), str(r.part)), str(r.load))
        if case not in seen:
            seen.add(case)
            out.append(case)
    return out


# ─── GAYA PENENTU PER SECTION (panduan memilih sampel) ──────────────────────

RATIO_CAP = 999.0  # rasio tak hingga (tahanan 0) ditulis sebagai 999

# kriteria -> (label alasan, kolom kombinasi di tabel)
CRITERIA: dict[str, tuple[str, str]] = {
    "M+": ("M_u+ maks", "Komb. M_u+"),
    "M-": ("M_u− maks", "Komb. M_u−"),
    "V": ("V_u maks", "Komb. V_u"),
    "T": ("T_u maks", "Komb. T_u"),
    "rM": ("rasio M maks", "Komb. rasio M"),
    "rV": ("rasio V maks", "Komb. rasio V"),
    "rT": ("rasio T maks", "Komb. rasio T"),
    "gov": ("penentu envelope", "Penentu envelope"),
}


def _pick(df: pd.DataFrame, col: str, how: str) -> tuple[float | None, str]:
    """Nilai dan kombinasi baris ekstrem `col` (max/min/absmax) atau (None, '')."""
    d = df.dropna(subset=[col])
    if how == "pos":
        d = d[d[col] > 0]
    elif how == "neg":
        d = d[d[col] < 0]
    if d.empty:
        return None, ""
    val = d[col].abs() if how in ("abs", "neg") else d[col]
    i = val.idxmax()
    return float(d.at[i, col]), str(d.at[i, "load"])


def section_force_table(res: BatchResult, runs: pd.DataFrame | None) -> pd.DataFrame:
    """Satu baris per section: kombinasi pemberi M_u+/M_u−/V_u/T_u terbesar,
    rasio gaya/tahanan sendiri terbesar (M, V, T), penentu envelope, jumlah
    run tidak OK. `runs` = res.runs (desain) atau res.installed (terpasang)."""
    cols = ["Station", "Elem", "Part"] + [
        c for k in ("M+", "M-", "V", "T") for c in (
            {"M+": "M_u+ maks (kN·m)", "M-": "M_u− maks (kN·m)",
             "V": "V_u maks (kN)", "T": "T_u maks (kN·m)"}[k], CRITERIA[k][1])
    ] + [c for k in ("M", "V", "T") for c in (f"Rasio {k}", f"Komb. rasio {k}")
         ] + ["Penentu envelope", "Tidak OK"]
    if runs is None or runs.empty:
        return pd.DataFrame(columns=cols)
    df = runs.copy()
    for k, ck in (("M", "phi_M_n"), ("V", "phi_V_n"), ("T", "phi_T_n")):
        ok = df[["M_u" if k == "M" else f"{k}_u", ck]].notna().all(axis=1)
        df[f"r{k}"] = float("nan")
        df.loc[ok, f"r{k}"] = demand_ratio(df[ok], k).clip(upper=RATIO_CAP)
    rows = []
    for sec in res.sections:
        g = df[(df.elem == sec.elem) & (df.part == sec.part)]
        if g.empty:
            continue
        row = {"Station": sec.station, "Elem": sec.elem, "Part": sec.part}
        for k, col, how, name in (("M+", "M_u", "pos", "M_u+ maks (kN·m)"),
                                  ("M-", "M_u", "neg", "M_u− maks (kN·m)"),
                                  ("V", "V_u", "abs", "V_u maks (kN)"),
                                  ("T", "T_u", "abs", "T_u maks (kN·m)")):
            v, ld = _pick(g, col, how)
            row[name] = None if v is None else (abs(v) if k in ("V", "T") else v)
            row[CRITERIA[k][1]] = ld
        for k in ("M", "V", "T"):
            v, ld = _pick(g, f"r{k}", "max")
            row[f"Rasio {k}"] = None if v is None else round(v, 3)
            row[f"Komb. rasio {k}"] = ld
        row["Penentu envelope"] = res.governing.get(sec.key, "")
        row["Tidak OK"] = int((g.status != "OK").sum())
        rows.append(row)
    return pd.DataFrame(rows, columns=cols)


def sample_cases(row: dict,
                 choices: list[str]) -> list[tuple[tuple[int, str], str, str]]:
    """(section, kombinasi, alasan) unik untuk satu baris tabel gaya penentu;
    kriteria dengan kombinasi sama digabung alasannya."""
    key = (int(row["Elem"]), str(row["Part"]))
    by_load: dict[str, list[str]] = {}
    for c in choices:
        label, col = CRITERIA[c]
        ld = row.get(col) or ""
        if ld:
            by_load.setdefault(ld, []).append(label)
    return [(key, ld, ", ".join(why)) for ld, why in by_load.items()]


def reports_zip(cases: list[tuple[tuple[int, str], str]], res: BatchResult,
                forces: dict, fcpe: dict, header: dict,
                progress=None,
                reasons: list[str] | None = None) -> tuple[bytes, list[str]]:
    """ZIP berisi laporan PDF untuk daftar (section, kombinasi).

    reasons (opsional, sejajar `cases`): alasan pemilihan, ditulis ke
    daftar_isi.csv di dalam ZIP.
    """
    secs = {s.key: s for s in res.sections}
    buf = io.BytesIO()
    errors = []
    index = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, (key, load) in enumerate(cases):
            sec = secs.get(key)
            fo = next((f for f in forces.get(key, []) if f["load"] == load), None)
            if sec is None or fo is None:
                errors.append(f"{key} {load}: data tidak ditemukan")
                continue
            try:
                pdf = section_report(sec, fo, fcpe.get(key), res, header)
            except Exception as e:  # noqa: BLE001 - dicatat di ZIP
                errors.append(f"{sec.label} {load}: {e}")
                continue
            part = sec.part.replace("[", "_").replace("]", "")
            name = f"box_girder_STA{sec.station:g}_{part}_{load}.pdf"
            zf.writestr(name, pdf)
            index.append({"file": name, "station": sec.station, "elem": sec.elem,
                          "part": sec.part, "kombinasi": load,
                          "alasan": reasons[i] if reasons else ""})
            if progress:
                progress(i + 1, len(cases), sec.label)
        if reasons and index:
            zf.writestr("daftar_isi.csv",
                        pd.DataFrame(index).to_csv(index=False).encode("utf-8-sig"))
        if errors:
            zf.writestr("errors.txt", "\n".join(errors))
    return buf.getvalue(), errors


def default_header(**kw) -> dict:
    h = {"client": "Client", "project": "Project", "project_number": "0001",
         "job": "001", "date": datetime.now().strftime("%d/%m/%Y"),
         "version": "V1", "engineer": "KFT", "checked_by": "AD", "reviewer": "AD"}
    h.update(kw)
    return h
