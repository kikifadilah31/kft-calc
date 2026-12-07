"""
Logika UI box girder tanpa tampilan: state input (`in_*`), penyusun
BoxGirderInput, header laporan, teks penulangan.

State memakai key `in_*` yang sama dengan UI Streamlit lama, sehingga file
input `.json` lama tetap bisa dibuka. Tidak ada kalkulasi rekayasa di sini.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from kft_calc import OutputFormat
from kft_calc.modules.box_girder.core import (
    AsMode,
    BarMode,
    BoxGirderInput,
    MomentSign,
    SegmentType,
    ShearProcedure,
    TendonLayer,
)
from kft_calc.modules.box_girder.defaults import (
    ELEMENT_ID,
    FCPE_DEFAULT,
    FORCE_DEFAULTS,
    SECTION_DEFAULTS,
    SECTION_INFO,
)

REPORT_TEMPLATE = Path(__file__).resolve().parent / "report.typ"
ENUM_KEYS = {
    "in_moment_sign": MomentSign, "in_segment_type": SegmentType,
    "in_shear_procedure": ShearProcedure, "in_As_mode": AsMode,
    "in_bar_mode": BarMode, "in_output_format": OutputFormat,
}
MODULE_NAME = "box_girder"
TENDON_COLS = ["ID", "A_ps", "y_p", "x_p", "f_pe"]
TORSION_GEO = (  # key, label, step
    ("A_o", "A_o - luas dalam lintasan aliran geser (mm²)", 100000.0),
    ("p_h", "p_h - keliling garis sumbu sengkang (mm)", 100.0),
    ("A_cp", "A_cp - luas keliling luar beton (mm²)", 100000.0),
    ("p_c", "p_c - keliling luar beton (mm)", 100.0),
    ("b_e", "b_e - tebal dinding efektif (mm)", 10.0),
)
BAR_GROUPS = (  # key s, key D, label
    ("s_slab_bar", "D_slab_bar", "Pelat (lentur + A_l)"),
    ("s_web_bar", "D_web_bar", "Web (A_l, muka luar)"),
    ("s", "d_stirrup", "Sengkang web"),
    ("s_at", "D_at", "A_t pelat atas/bawah"),
)
AL_RATIOS = (("Al_ratio_top", "Pelat atas"), ("Al_ratio_bot", "Pelat bawah"),
             ("Al_ratio_web_left", "Web kiri"), ("Al_ratio_web_right", "Web kanan"))


def default_state() -> dict:
    D = SECTION_DEFAULTS
    s = {
        "in_moment_sign": MomentSign.NEGATIVE,
        "in_segment_type": SegmentType.NON_SEGMENTAL,
        "in_shear_procedure": ShearProcedure.GENERAL,
        "in_phi_flexure_max": 1.0, "in_phi_v": 0.90, "in_phi_c": 0.75,
        "in_fc": 50.0, "in_fpe": 1100.0, "in_fy": 420.0, "in_fpu": 1860.0,
        "in_fpy_ratio": 0.90, "in_lam": 1.0, "in_wc": 2400.0, "in_Ep": 197000.0,
        "in_Es": 200000.0,
        "in_h": D["h"], "in_b_top": D["b_top"], "in_t_top": D["t_top"],
        "in_t_web": D["t_web"], "in_b_bot": D["b_bot"], "in_t_bot": D["t_bot"],
        "in_d_duct": 100.0, "in_duct_grouted": True,
        "in_use_b_cant": False,
        "in_b_cant": max((D["b_top"] - D["b_bot"]) / 2 - 500.0, 0.0),
        "in_ovr_A_g": True, "in_val_A_g": D["A_g_override"],
        "in_ovr_I_g": True, "in_val_I_g": D["I_g_override"],
        "in_ovr_Sc": True, "in_val_Stop": D["S_top_override"],
        "in_val_Sbot": D["S_bot_override"],
        "in_ovr_y_t": False, "in_val_y_t": 3071.3,
        "in_ovr_f_cpe": True, "in_val_f_cpe": FCPE_DEFAULT,
        "in_ovr_A_o": True, "in_val_A_o": D["A_o_override"],
        "in_ovr_p_h": True, "in_val_p_h": D["p_h_override"],
        "in_ovr_A_cp": False, "in_val_A_cp": 2.0e7,
        "in_ovr_p_c": False, "in_val_p_c": 3.0e4,
        "in_ovr_b_e": True, "in_val_b_e": D["b_e_override"],
        "in_tendon_text": "",
        "in_As_mode": AsMode.DESIGN, "in_A_s": 20000.0,
        "in_d_s": round(D["h"] - 100.0, 1),
        "in_bar_mode": BarMode.SPACING, "in_cover": 50.0,
        "in_n_legs": 2, "in_n_legs_max": 6,
        "in_s_slab_bar": 150.0, "in_D_slab_bar": 32.0,
        "in_s_web_bar": 200.0, "in_D_web_bar": 22.0,
        "in_s": 150.0, "in_d_stirrup": 19.0,
        "in_s_at": 150.0, "in_D_at": 16.0,
        "in_ovr_al": False, "in_Al_ratio_top": 0.363, "in_Al_ratio_bot": 0.363,
        "in_Al_ratio_web_left": 0.137, "in_Al_ratio_web_right": 0.137,
        "in_ovr_as": False, "in_As_ratio_cantilever": 0.45,
        "in_station": SECTION_INFO["station"], "in_elem": SECTION_INFO["elem"],
        "in_part": SECTION_INFO["part"], "in_element_id": ELEMENT_ID,
        "in_client": "Client", "in_project": "Project",
        "in_project_number": "0001", "in_job": "001", "in_version": "V1",
        "in_engineer": "KFT", "in_checked_by": "AD", "in_reviewer": "AD",
        "in_output_format": OutputFormat.PDF,
    }
    s.update({f"in_{k}": float(v) for k, v in FORCE_DEFAULTS.items()})
    return s


def tendon_rows(tendons: list[TendonLayer]) -> list[dict]:
    return [{"ID": t.id, "A_ps": t.A_ps, "y_p": t.y_p, "x_p": t.x_p, "f_pe": t.f_pe}
            for t in tendons]


def _f(v) -> float | None:
    """Angka dari sel/isian; kosong -> None."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def tendons_from_rows(rows: list[dict]) -> list[TendonLayer]:
    out = []
    for r in rows:
        a, y = _f(r.get("A_ps")), _f(r.get("y_p"))
        if a and y and a > 0 and y > 0:
            out.append(TendonLayer(id=str(r.get("ID") or ""), A_ps=a, y_p=y,
                                   x_p=_f(r.get("x_p")), f_pe=_f(r.get("f_pe"))))
    return out


def _y_t(S: dict) -> float | None:
    """y_t untuk gambar notasi dari input manual (aturan sama dengan core)."""
    if not S["in_ovr_Sc"]:
        return S["in_val_y_t"] if S["in_ovr_y_t"] else None
    st_, ig = S["in_val_Stop"], S["in_val_I_g"] if S["in_ovr_I_g"] else None
    if st_ and ig:
        return ig / st_
    sb = S["in_val_Sbot"]
    return S["in_h"] * sb / (st_ + sb) if st_ and sb else None


def geometry(S: dict) -> dict:
    return {"h": S["in_h"], "b_top": S["in_b_top"], "t_top": S["in_t_top"],
            "b_bot": S["in_b_bot"], "t_bot": S["in_t_bot"], "t_web": S["in_t_web"],
            "b_cant": S["in_b_cant"] if S["in_use_b_cant"] else None,
            "d_duct": S["in_d_duct"], "y_t": _y_t(S)}


def build_input(S: dict, rows: list[dict]) -> BoxGirderInput:
    """BoxGirderInput dari state (aturan sama dengan UI Streamlit)."""
    ov = {}
    if S["in_ovr_A_g"]:
        ov["A_g_override"] = S["in_val_A_g"]
    if S["in_ovr_I_g"]:
        ov["I_g_override"] = S["in_val_I_g"]
    if S["in_ovr_Sc"]:
        ov["S_top_override"] = S["in_val_Stop"]
        if not S["in_ovr_I_g"]:
            ov["S_bot_override"] = S["in_val_Sbot"]
    elif S["in_ovr_y_t"]:
        ov["y_t_override"] = S["in_val_y_t"]
    if S["in_ovr_f_cpe"]:
        ov["f_cpe_override"] = S["in_val_f_cpe"]
    for key, _, _ in TORSION_GEO:
        if S[f"in_ovr_{key}"]:
            ov[f"{key}_override"] = S[f"in_val_{key}"]
    ratios = {}
    if S["in_ovr_al"]:
        ratios = {k: S[f"in_{k}"] for k, _ in AL_RATIOS}
    if S["in_ovr_as"]:
        ratios["As_ratio_cantilever"] = S["in_As_ratio_cantilever"]
    mode = BarMode(S["in_bar_mode"])
    bars = {}
    for ks, kd, _ in BAR_GROUPS:
        if mode in (BarMode.SPACING, BarMode.CHECK):
            bars[ks] = S[f"in_{ks}"]
        if mode in (BarMode.DIAMETER, BarMode.CHECK):
            bars[kd] = S[f"in_{kd}"]
    bars.setdefault("d_stirrup", 19.0)
    bars.setdefault("s", 150.0)
    seg = SegmentType(S["in_segment_type"])
    proc = (ShearProcedure.GENERAL if seg == SegmentType.NON_SEGMENTAL
            else ShearProcedure(S["in_shear_procedure"]))
    as_mode = AsMode(S["in_As_mode"])
    n_legs = int(S["in_n_legs"])
    return BoxGirderInput(
        fc=S["in_fc"], lam=S["in_lam"], wc=S["in_wc"], fpu=S["in_fpu"],
        fpy_ratio=S["in_fpy_ratio"], fpe=S["in_fpe"], Ep=S["in_Ep"], Es=S["in_Es"],
        fy=S["in_fy"], h=S["in_h"], b_top=S["in_b_top"], t_top=S["in_t_top"],
        t_web=S["in_t_web"], b_bot=S["in_b_bot"], t_bot=S["in_t_bot"],
        d_duct=S["in_d_duct"], duct_grouted=S["in_duct_grouted"],
        tendons=tendons_from_rows(rows),
        A_s=S["in_A_s"] if as_mode == AsMode.GIVEN else 20000.0, d_s=S["in_d_s"],
        M_u=S["in_M_u"], V_u=S["in_V_u"], V_p=S["in_V_p"], T_u=S["in_T_u"],
        N_u=S["in_N_u"], moment_sign=MomentSign(S["in_moment_sign"]),
        segment_type=seg, shear_procedure=proc,
        phi_flexure_max=S["in_phi_flexure_max"], phi_v=S["in_phi_v"],
        phi_c=S["in_phi_c"], b_cant=S["in_b_cant"] if S["in_use_b_cant"] else None,
        As_mode=as_mode, bar_mode=mode, cover=S["in_cover"], n_legs=n_legs,
        n_legs_max=max(int(S["in_n_legs_max"]), n_legs), **bars, **ov, **ratios,
    )


def header_info(S: dict) -> dict:
    keys = ("client", "project", "project_number", "job", "version", "engineer",
            "checked_by", "reviewer", "station", "elem", "part")
    h = {k: S[f"in_{k}"] for k in keys}
    h["date"] = datetime.now().strftime("%d/%m/%Y")
    return h



def bars_label(r) -> str:
    if not r.D:
        return "-"
    if r.zone == "stirrup":
        return f"{r.n} kaki D{r.D:.0f}-{r.spacing:.0f}"
    if r.n == 0:
        return f"D{r.D:.0f}-{r.spacing:.0f}"
    b = f"{r.bundle}" if r.bundle > 1 else ""
    return f"{r.n} {b}D{r.D:.0f}-{r.spacing:.0f}"


