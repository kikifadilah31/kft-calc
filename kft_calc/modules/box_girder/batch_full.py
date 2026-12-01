"""
Output lengkap batch box girder: semua input dan hasil antara per section x
kombinasi, dikelompokkan per sheet Excel (Input, Penampang, Lentur, Geser,
Torsi, ...). Tidak ada kalkulasi rekayasa di sini; hanya meratakan
`BoxGirderInput` / `BoxGirderOutput` menjadi baris tabel.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import pandas as pd

from kft_calc.modules.box_girder.core import BoxGirderInput, BoxGirderOutput

if TYPE_CHECKING:  # pragma: no cover
    from kft_calc.modules.box_girder.batch import BatchResult

# Urutan sheet dan keterangannya
SHEETS: dict[str, str] = {
    "Kapasitas": "Gaya terfaktor vs tahanan terfaktor seluruh box, status run",
    "Input": "Input perhitungan tiap run (material, geometri, gaya, mode tulangan)",
    "Penampang": "Parameter material dan properti penampang (5.4, 5.6.3)",
    "Lentur": "Lentur metode pendekatan 5.6.3.1.1 / 5.6.3.2.2 dan tulangan minimum "
              "5.6.3.3",
    "Kompatibilitas regangan": "Lentur kompatibilitas regangan 5.6.3.2.5 (bila "
                               "dihitung)",
    "Geser": "Geser prosedur umum 5.7.3 (per web) atau segmental 5.12.5.3.8 (box)",
    "Torsi": "Torsi 5.7.2.1, 5.7.3.6, 5.12.5.3.8d",
    "Longitudinal 5.7.3.5": "Tulangan longitudinal akibat geser 5.7.3.5-1",
    "Distribusi tulangan": "Pembagian A_l torsi dan A_s sisi tarik ke pelat/web",
    "Desain A_s": "Kebutuhan dan pemilihan A_s lentur (mode desain)",
    "Sengkang & A_t": "Pemilihan sengkang web dan A_t pelat atas/bawah",
    "Cek": "Semua pemeriksaan: satu baris per run x pemeriksaan",
    "Resume tulangan": "Resume diameter-spasi: satu baris per run x bagian",
    "Tendon": "Tendon per section (tidak bergantung kombinasi)",
}

# Satuan per nama field (field yang tidak terdaftar ditulis tanpa satuan)
_MM = ("h", "b_top", "t_top", "t_web", "b_bot", "b_cant", "t_bot", "d_duct",
       "d_s", "d_stirrup", "s", "s_slab_bar", "s_web_bar", "D_slab_bar",
       "D_web_bar", "s_at", "D_at", "cover", "y_ps", "y_t", "y_b", "b_comp",
       "hf", "b_w", "t_tension_slab", "d_p", "d_t", "e", "y_tension", "y_t_geo",
       "y_p_c", "y_ps_P", "b_cell_top", "t_web_h", "c_rect", "a_rect", "c", "a",
       "d_e", "d_v", "b_v", "s_max", "d", "p_h", "p_c", "b_e", "w_top_cl",
       "w_bot_cl", "h_cl", "l_web_cl", "p_h_geo", "p_c_geo", "b_e_geo",
       "be_limit", "y_C", "width", "spacing", "D", "length", "y_p", "x_p",
       "y_t_override", "p_h_override", "p_c_override", "b_e_override")
_MM2 = ("A_strand", "A_s", "A_g", "A_ps", "A_g_geo", "A_outer", "A_void", "As_used",
        "A_c", "A_bar", "A_o", "A_cp", "A_o_geo", "A_cp_geo", "A_l", "A_l_top",
        "A_l_bot", "A_l_web_left", "A_l_web_right", "A_s_cantilever", "A_s_cell",
        "A_s_tension_total", "A_s_req", "A_s_req_flex", "A_s_prov", "A_req",
        "A_prov", "A_g_override", "A_o_override", "A_cp_override")
_MPA = ("fc", "fpu", "fpe", "Ep", "Es", "fy", "fpy", "fr", "Ec", "f_pe_avg", "fps",
        "fcpe", "fcpe_geo", "stress_block", "v_u", "f_pc", "stress_combo",
        "stress_limit", "f_cpe_override", "f_pe")
_KN = ("V_u", "V_p", "N_u", "P_e", "C", "T", "V_u_web", "V_p_web", "V_shear_eps",
       "V_c", "transverse_limit", "V_s", "V_n_sum", "V_n", "V_n_max", "phi_V_n",
       "V_u_star", "V_eff", "V_s_web", "V_n_web", "phi_V_n_web", "V_s_total",
       "demand", "capacity", "vn_demand", "vn_max")
_KNM = ("M_u", "T_u", "M_n", "M_r", "M_cr", "M_min", "M_r_governing", "M_u_web",
        "T_cr", "T_lim", "target", "M_r0", "phi_M_n", "phi_T_n")
_MM2_MM = ("Av_s_req", "Av_s_prov", "Av_s_min", "At_s_req", "Av_s_shear",
           "Av_s_per_leg", "leg_req", "leg_prov", "q", "q_shear", "q_min",
           "At_s_avail")
UNITS: dict[str, str] = {
    **dict.fromkeys(_MM, "mm"), **dict.fromkeys(_MM2, "mm²"),
    **dict.fromkeys(_MPA, "MPa"), **dict.fromkeys(_KN, "kN"),
    **dict.fromkeys(_KNM, "kN·m"), **dict.fromkeys(_MM2_MM, "mm²/mm"),
    "wc": "kg/m³", "I_g": "mm⁴", "I_g_geo": "mm⁴", "I_g_override": "mm⁴",
    "S_tension": "mm³", "S_top": "mm³", "S_bot": "mm³", "S_top_override": "mm³",
    "S_bot_override": "mm³", "psi_deg": "°", "theta": "°", "diff_pct": "%",
    "eps_s_num": "N", "eps_s_den": "N", "r2": "mm²",
}
# Satuan yang tergantung konteks (kolom gaya di Cek memakai kolom "satuan")
_NO_UNIT_SHEETS = {"Cek"}

KEY_COLS = ["Station", "Elem", "Part", "Kombinasi", "M_u (kN·m)", "V_u (kN)",
            "T_u (kN·m)", "N_u (kN)", "Status run"]


def _label(field: str, prefix: str = "") -> str:
    unit = UNITS.get(field)
    name = f"{prefix}{field}"
    return f"{name} ({unit})" if unit else name


def _scalars(data: dict | None, prefix: str = "", skip: tuple = ()) -> dict:
    """Field skalar (bukan list/dict) dengan label bersatuan."""
    if not data:
        return {}
    return {_label(k, prefix): v for k, v in data.items()
            if k not in skip and not isinstance(v, (list, dict))}


def run_keys(station: float, elem: int, part: str, force: dict,
             status: str) -> dict:
    """Kolom kunci tiap baris: section, kombinasi, gaya CSV (My bertanda)."""
    return {"Station": station, "Elem": elem, "Part": part,
            "Kombinasi": force["load"], "M_u (kN·m)": force["My"],
            "V_u (kN)": force["Vz"], "T_u (kN·m)": force["T"],
            "N_u (kN)": force["N"], "Status run": status}


def flatten_run(keys: dict, inp: BoxGirderInput,
                out: BoxGirderOutput) -> dict[str, list[dict]]:
    """Satu run -> baris per sheet (sheet panjang bisa lebih dari satu baris)."""
    i = inp.model_dump(mode="json")
    o = out.model_dump(mode="json")
    checks = o["checks"]
    ratios = [c["ratio"] for c in checks]
    rows: dict[str, list[dict]] = {}

    def one(sheet: str, data: dict) -> None:
        rows[sheet] = [{**keys, **data}]

    one("Kapasitas", {
        **_scalars(o["capacity"]),
        "rasio maks": max(ratios) if ratios else 0.0,
        "pemeriksaan tidak OK": "; ".join(c["name"] for c in checks
                                          if c["status"] != "OK"),
    })
    one("Input", {**_scalars(i), "jumlah tendon": len(i.get("tendons") or [])})
    one("Penampang", {**_scalars(o["material"]),
                      **_scalars(o["section"], skip=("tendon_rows",))})
    one("Lentur", {**_scalars(o["flexure"]), **_scalars(o["min_reinf"]),
                   "lentur penentu": o["flexure_governing"],
                   _label("M_r_governing"): o["M_r_governing"]})
    one("Kompatibilitas regangan", {
        **_scalars(o["strain_compat"]),
        "catatan": o["strain_compat_note"] or ""})
    shear = o["shear_general"] or o["shear_segmental"] or {}
    one("Geser", {"prosedur": "umum (per web)" if o["shear_general"]
                  else "segmental (box)", **_scalars(shear)})
    one("Torsi", _scalars(o["torsion"]))
    one("Longitudinal 5.7.3.5", _scalars(o["longitudinal"]))
    one("Distribusi tulangan", _scalars(o["rebar"]))
    one("Desain A_s", _scalars(o["as_design"]))
    one("Sengkang & A_t", {**_scalars(o["stirrup_design"], "sengkang "),
                            **_scalars(o["at_design"], "A_t ")})
    rows["Cek"] = [{**keys, "pemeriksaan": c["name"], "pasal": c["clause"],
                    "satuan": c["unit"], "kebutuhan": c["demand"],
                    "kapasitas": c["capacity"], "rasio": c["ratio"],
                    "status": c["status"]} for c in checks]
    rows["Resume tulangan"] = [{**keys, **_scalars(r)} for r in o["schedule"]]
    return rows


def error_rows(keys: dict, message: str) -> dict[str, list[dict]]:
    """Run gagal: dicatat di sheet Kapasitas."""
    return {"Kapasitas": [{**keys, "pemeriksaan tidak OK": message}]}


def tendon_rows(station: float, elem: int, part: str,
                out: BoxGirderOutput) -> list[dict]:
    """Tendon satu section (dipakai sekali per section)."""
    return [{"Station": station, "Elem": elem, "Part": part,
             **_scalars(t)} for t in out.section.tendon_rows]


def merge(store: dict[str, list[dict]], rows: dict[str, list[dict]]) -> None:
    for sheet, lst in rows.items():
        store.setdefault(sheet, []).extend(lst)


# ─── EXCEL ──────────────────────────────────────────────────────────────────


def _columns(rows: list[dict]) -> list[str]:
    """Kolom kunci lebih dulu, lalu kolom lain sesuai urutan kemunculan."""
    seen = list(dict.fromkeys(k for r in rows for k in r))
    lead = [c for c in KEY_COLS if c in seen]
    return lead + [c for c in seen if c not in lead]


def _frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=_columns(rows))


def _info_rows(res: BatchResult) -> list[dict]:
    from kft_calc.modules.box_girder.batch_output import _settings_rows

    rows = [{"Bagian": "Sheet", "Nama": k, "Keterangan": v}
            for k, v in SHEETS.items()]
    if res.installed_full:
        rows.append({"Bagian": "Sheet", "Nama": "Terpasang - ...",
                     "Keterangan": "Sama seperti di atas, dihitung ulang dengan "
                                   "tulangan envelope terpasang (mode cek)"})
    rows += [
        {"Bagian": "Kolom kunci", "Nama": "M_u, V_u, T_u, N_u",
         "Keterangan": "Gaya dari CSV apa adanya: My+ = momen positif (tarik "
                       "bawah), N tarik positif; perhitungan memakai nilai "
                       "absolut M_u, V_u, T_u, V_p = 0"},
        {"Bagian": "Kolom kunci", "Nama": "Status run",
         "Keterangan": "OK bila semua pemeriksaan run tersebut terpenuhi"},
        {"Bagian": "Satuan", "Nama": "(satuan)",
         "Keterangan": "Tertulis di nama kolom; kolom tanpa satuan = tak "
                       "berdimensi, teks, atau ya/tidak"},
        {"Bagian": "Satuan", "Nama": "Geser umum",
         "Keterangan": "Nilai per web (V_u_web, V_c, V_s, phi_V_n); segmental "
                       "untuk seluruh box"},
    ]
    rows += [{"Bagian": "Pengaturan", "Nama": r["Parameter"], "Keterangan": r["Nilai"]}
             for r in _settings_rows(res)]
    return rows


def _write(wb, fmt, name: str, rows: list[dict]) -> None:
    """Tulis satu sheet langsung dengan xlsxwriter (cepat untuk ribuan run)."""
    cols = _columns(rows)
    ws = wb.add_worksheet(name[:31])
    for j, col in enumerate(cols):
        ws.set_column(j, j, min(max(len(str(col)) + 2, 10), 48))
    ws.freeze_panes(1, 4 if "Kombinasi" in cols else 0)
    ws.autofilter(0, 0, max(len(rows), 1), max(len(cols) - 1, 0))
    ws.write_row(0, 0, cols, fmt)
    for i, r in enumerate(rows, start=1):
        ws.write_row(i, 0, [r.get(c) for c in cols])


def full_excel(res: BatchResult) -> bytes:
    """Workbook output lengkap (desain per kombinasi + terpasang bila ada)."""
    import xlsxwriter

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"constant_memory": True,
                                   "nan_inf_to_errors": True})
    head = wb.add_format({"bold": True, "text_wrap": True, "valign": "top",
                          "bg_color": "#e8eef5", "border": 1})
    _write(wb, head, "Keterangan", _info_rows(res))
    for prefix, store in (("", res.full), ("Terpasang - ", res.installed_full)):
        if not store:
            continue
        for sheet in SHEETS:
            if prefix and sheet == "Tendon":
                continue  # sama dengan desain
            if store.get(sheet):
                _write(wb, head, f"{prefix}{sheet}", store[sheet])
    wb.close()
    return buf.getvalue()
