"""
Batch desain tulangan box girder per section dari data model.

Masukan (CSV dari model, di-upload user):
    - design properties: satu baris per section (Station, Elem, Part, geometri,
      properti penampang, dan kolom tendon ``Aps/yp/xp/fpe <ID>``),
    - gaya ultimate: satu baris per section x kombinasi (Axial, Shear-z,
      Torsion, Moment-y, ...),
    - tegangan PR: Sig-xx(Summation) di Pos-1/2 (atas) dan Pos-3/4 (bawah).

Setiap section x kombinasi dihitung dalam mode desain (A_s iterasi, tulangan
mode spasi atau diameter). Hasil per bagian tulangan (zone resume) diambil
envelope-nya: baris dengan kebutuhan terbesar di antara semua kombinasi.

Konvensi (keputusan User):
    - Moment-y positif = momen positif (tarik bawah); M_u = |Moment-y|.
    - Axial positif = tarik (N_u); V_u = |Shear-z|; T_u = |Torsion|; V_p = 0.
    - Shear-y dan Moment-z (lateral) diabaikan.
    - Sig-xx negatif = tekan. f_cpe = max(0, -rata-rata dua posisi di serat
      tarik / 1000) MPa.
    - Penampang tanpa tendon aktif dihitung sebagai beton bertulang.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd
from pydantic import BaseModel, Field

from kft_calc.modules.box_girder import batch_full as bf
from kft_calc.modules.box_girder.core import (
    AsMode,
    BarMode,
    BoxGirderInput,
    BoxGirderOutput,
    MomentSign,
    SegmentType,
    ShearProcedure,
    TendonLayer,
    calculate_box_girder,
)

logger = logging.getLogger(__name__)

# Bagian tulangan (zone resume) dan labelnya
ZONES: list[tuple[str, str]] = [
    ("top_cant", "Pelat atas - kantilever"),
    ("top_cell", "Pelat atas - sel"),
    ("bot", "Pelat bawah"),
    ("web_left", "Web kiri (A_l)"),
    ("web_right", "Web kanan (A_l)"),
    ("stirrup", "Sengkang web"),
    ("at_top", "A_t pelat atas"),
    ("at_bot", "A_t pelat bawah"),
]
ZONE_LABEL = dict(ZONES)
TRANSVERSE = {"stirrup", "at_top", "at_bot"}


# ─── PENGATURAN ─────────────────────────────────────────────────────────────


class BatchSettings(BaseModel):
    """Pengaturan global batch (sama untuk semua section dan kombinasi)."""

    fc: float = Field(default=50.0, gt=0, le=103)
    fy: float = Field(default=420.0, gt=0)
    fpu: float = Field(default=1860.0, gt=0)
    fpy_ratio: float = Field(default=0.90, gt=0, lt=1)
    fpe: float = Field(default=1100.0, gt=0, description="f_pe cadangan")
    Ep: float = Field(default=197000.0, gt=0)
    Es: float = Field(default=200000.0, gt=0)
    lam: float = Field(default=1.0, gt=0, le=1.0)
    wc: float = Field(default=2400.0, gt=1000, le=2600)
    phi_flexure_max: float = Field(default=1.0, gt=0, le=1.0)
    phi_v: float = Field(default=0.90, gt=0, le=1.0)
    phi_c: float = Field(default=0.75, gt=0, le=1.0)
    segment_type: SegmentType = SegmentType.NON_SEGMENTAL
    shear_procedure: ShearProcedure = ShearProcedure.GENERAL
    bar_mode: BarMode = BarMode.SPACING
    s_slab_bar: float = Field(default=150.0, gt=0)
    D_slab_bar: float = Field(default=32.0, gt=0)
    s_web_bar: float = Field(default=200.0, gt=0, le=450)
    D_web_bar: float = Field(default=22.0, gt=0)
    s: float = Field(default=150.0, gt=0, description="Spasi sengkang")
    d_stirrup: float = Field(default=19.0, gt=0)
    s_at: float = Field(default=150.0, gt=0)
    D_at: float = Field(default=16.0, gt=0)
    d_s_offset: float = Field(
        default=100.0, gt=0,
        description="Jarak A_s dari serat tarik (mm): d_s = H - offset",
    )
    cover: float = Field(default=50.0, gt=0)
    n_legs: int = Field(default=2, ge=2, le=12, description="Kaki sengkang/web min")
    n_legs_max: int = Field(default=6, ge=2, le=12, description="Kaki maks desain")
    d_duct: float = Field(default=100.0, ge=0)
    duct_grouted: bool = True
    low_fpe: str = Field(
        default="ignore",
        description="Tendon dengan f_pe < 0.5 f_pu: ignore (tidak dihitung), "
                    "keep (tetap dihitung, di luar batas 5.6.3.1.1), skip "
                    "(section dilewati)",
    )
    fcpe_load: str = Field(
        default="PR", description="Nama beban prategang di CSV tegangan"
    )


# ─── DATA SECTION ───────────────────────────────────────────────────────────


@dataclass
class SectionData:
    station: float
    elem: int
    part: str
    geometry: dict
    tendons: list[TendonLayer]

    @property
    def key(self) -> tuple[int, str]:
        return (self.elem, self.part)

    @property
    def label(self) -> str:
        return f"Sta {self.station:g} | {self.elem} {self.part}"


@dataclass
class BatchResult:
    settings: BatchSettings
    sections: list[SectionData]
    detail: pd.DataFrame  # section x kombinasi x zone
    runs: pd.DataFrame  # section x kombinasi (status, rasio, A_s)
    envelope: pd.DataFrame  # section x zone (envelope)
    summary: pd.DataFrame  # zone (maksimum seluruh stationing)
    governing: dict = field(default_factory=dict)  # key -> kombinasi penentu
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Hitung ulang semua kombinasi dengan tulangan envelope terpasang (opsional)
    installed: pd.DataFrame | None = None
    # Output lengkap per sheet (batch_full): desain per kombinasi dan terpasang
    full: dict = field(default_factory=dict)
    installed_full: dict | None = None


LOW_FPE_POLICIES = {
    "ignore": "Abaikan tendon tersebut (A_ps dan P_e-nya tidak dihitung)",
    "keep": "Tetap dihitung (di luar batas 5.6.3.1.1, diberi peringatan)",
    "skip": "Lewati section tersebut",
}


def low_fpe_tendons(sec: SectionData, st: BatchSettings) -> list[TendonLayer]:
    """Tendon aktif dengan f_pe < 0.5 f_pu (batas metode pendekatan 5.6.3.1.1)."""
    lim = 0.5 * st.fpu
    return [t for t in sec.tendons if t.f_pe is not None and t.f_pe < lim]


def _clean(name: str) -> str:
    """Normalisasi nama kolom: hapus BOM/spasi, huruf kecil, alfanumerik."""
    return re.sub(r"[^a-z0-9]", "", str(name).replace("﻿", "").lower())


def _find(df: pd.DataFrame, prefix: str) -> str:
    target = _clean(prefix)
    for col in df.columns:
        if _clean(col).startswith(target):
            return col
    raise ValueError(f"Kolom '{prefix}' tidak ditemukan.")


# ─── PEMBACA CSV ────────────────────────────────────────────────────────────


GEOM_COLS = {
    "H": "h", "b_top": "b_top", "hf_top": "t_top", "b_bottom": "b_bot",
    "hf_bottom": "t_bot", "bw": "bw", "be": "b_e_override", "A": "A_g_override",
    "Ao": "A_o_override", "Ph": "p_h_override", "Sc_top": "S_top_override",
    "Sc_bottom": "S_bot_override", "Ix": "I_g_override",
}


def read_properties(df: pd.DataFrame) -> list[SectionData]:
    """Baca design properties: geometri + tendon aktif (Aps > 0) per section."""
    df = df.rename(columns=lambda c: str(c).replace("﻿", "").strip())
    tendon_ids = [c[4:] for c in df.columns if c.startswith("Aps ")]
    out: list[SectionData] = []
    for _, r in df.iterrows():
        geo = {}
        for src, dst in GEOM_COLS.items():
            if src in df.columns and not pd.isna(r[src]):
                geo[dst] = float(r[src])
        tendons = []
        for tid in tendon_ids:
            aps = r.get(f"Aps {tid}")
            if pd.isna(aps) or float(aps) <= 0:
                continue
            fpe = r.get(f"fpe {tid}")
            xp = r.get(f"xp {tid}")
            tendons.append(TendonLayer(
                id=tid, A_ps=float(aps), y_p=float(r[f"yp {tid}"]),
                x_p=None if xp is None or pd.isna(xp) else float(xp),
                f_pe=None if fpe is None or pd.isna(fpe) else float(fpe),
            ))
        out.append(SectionData(
            station=float(r["Station"]), elem=int(r["Elem"]), part=str(r["Part"]),
            geometry=geo, tendons=tendons,
        ))
    return out


def read_forces(df: pd.DataFrame) -> dict[tuple[int, str], list[dict]]:
    """Baca gaya ultimate per section: daftar kombinasi (load, N, Vz, T, My)."""
    c_el, c_ld, c_pt = _find(df, "Elem"), _find(df, "Load"), _find(df, "Part")
    c_n, c_v = _find(df, "Axial"), _find(df, "Shear-z")
    c_t, c_m = _find(df, "Torsion"), _find(df, "Moment-y")
    out: dict[tuple[int, str], list[dict]] = {}
    for _, r in df.iterrows():
        out.setdefault((int(r[c_el]), str(r[c_pt])), []).append({
            "load": str(r[c_ld]), "N": float(r[c_n]), "Vz": float(r[c_v]),
            "T": float(r[c_t]), "My": float(r[c_m]),
        })
    return out


def read_fcpe(df: pd.DataFrame, load: str = "PR") -> dict[tuple[int, str], dict]:
    """Baca Sig-xx(Summation) beban prategang: rata-rata atas (Pos-1/2) dan
    bawah (Pos-3/4) dalam kN/m2 (negatif = tekan)."""
    c_el, c_ld, c_pt = _find(df, "Elem"), _find(df, "Load"), _find(df, "Part")
    c_pos, c_sig = _find(df, "SectionPosition"), _find(df, "Sig-xx(Summation)")
    sub = df[df[c_ld].astype(str) == load]
    if sub.empty:
        raise ValueError(f"Beban '{load}' tidak ada di CSV tegangan.")
    out: dict[tuple[int, str], dict] = {}
    for (el, pt), g in sub.groupby([c_el, c_pt]):
        pos = {str(p).strip().lower(): float(v) for p, v in zip(g[c_pos], g[c_sig])}
        top = [pos[k] for k in ("pos-1", "pos-2") if k in pos]
        bot = [pos[k] for k in ("pos-3", "pos-4") if k in pos]
        out[(int(el), str(pt))] = {
            "top": sum(top) / len(top) if top else 0.0,
            "bot": sum(bot) / len(bot) if bot else 0.0,
        }
    return out


# ─── MASUKAN PER KOMBINASI ──────────────────────────────────────────────────


def fcpe_from_stress(sigma_kn_m2: float) -> float:
    """f_cpe (MPa, tekan positif) dari Sig-xx (kN/m2, negatif = tekan); tarik -> 0."""
    return max(0.0, -sigma_kn_m2 / 1000.0)


def build_input(sec: SectionData, force: dict, fcpe: dict | None,
                st: BatchSettings) -> BoxGirderInput:
    """BoxGirderInput untuk satu section dan satu kombinasi (mode desain)."""
    g = sec.geometry
    sign = MomentSign.NEGATIVE if force["My"] < 0 else MomentSign.POSITIVE
    low = low_fpe_tendons(sec, st)
    tendons = list(sec.tendons)
    if low and st.low_fpe == "ignore":
        low_ids = {t.id for t in low}
        tendons = [t for t in tendons if t.id not in low_ids]
    elif low and st.low_fpe == "skip":
        raise ValueError(
            f"{len(low)} tendon dengan f_pe < 0.5 f_pu; section dilewati."
        )
    f_cpe = None
    if tendons and fcpe is not None:
        sigma = fcpe["top"] if sign == MomentSign.NEGATIVE else fcpe["bot"]
        f_cpe = fcpe_from_stress(sigma)
    geo = {k: v for k, v in g.items() if k != "bw"}
    return BoxGirderInput(
        fc=st.fc, lam=st.lam, wc=st.wc, fpu=st.fpu, fpy_ratio=st.fpy_ratio,
        fpe=st.fpe, Ep=st.Ep, Es=st.Es, fy=st.fy,
        t_web=g["bw"] / 2, d_duct=st.d_duct, duct_grouted=st.duct_grouted,
        tendons=tendons, A_s=0.0, d_s=g["h"] - st.d_s_offset,
        allow_low_fpe=st.low_fpe == "keep",
        d_stirrup=st.d_stirrup, s=st.s,
        M_u=abs(force["My"]), V_u=abs(force["Vz"]), V_p=0.0, T_u=abs(force["T"]),
        N_u=force["N"], moment_sign=sign, segment_type=st.segment_type,
        shear_procedure=st.shear_procedure, phi_flexure_max=st.phi_flexure_max,
        phi_v=st.phi_v, phi_c=st.phi_c, As_mode=AsMode.DESIGN,
        bar_mode=st.bar_mode, s_slab_bar=st.s_slab_bar, D_slab_bar=st.D_slab_bar,
        s_web_bar=st.s_web_bar, D_web_bar=st.D_web_bar, s_at=st.s_at, D_at=st.D_at,
        cover=st.cover, n_legs=st.n_legs, n_legs_max=max(st.n_legs_max, st.n_legs),
        f_cpe_override=f_cpe, **geo,
    )


def _demand(row) -> float:
    """Ukuran kebutuhan envelope: luas (longitudinal) atau q = A/s (transversal)."""
    if row["zone"] in TRANSVERSE:
        return row["A_req"] / row["s"] if row["s"] else 0.0
    return row["A_req"]


# ─── EKSEKUSI ───────────────────────────────────────────────────────────────


CAP_KEYS = ("M_u", "phi_M_n", "V_u", "phi_V_n", "T_u", "phi_T_n", "T_lim")


def _cap_fields(res: BoxGirderOutput) -> dict:
    c = res.capacity
    return {k: getattr(c, k) for k in CAP_KEYS} if c else dict.fromkeys(CAP_KEYS)


def _run_section(sec: SectionData, forces: list[dict], fcpe: dict | None,
                 st: BatchSettings, full: dict | None = None
                 ) -> tuple[list[dict], list[dict], list[str]]:
    detail, runs, errors = [], [], []
    first = True
    for fo in forces:
        base = {"station": sec.station, "elem": sec.elem, "part": sec.part,
                "load": fo["load"], "My": fo["My"], "Vz": fo["Vz"], "T": fo["T"],
                "N": fo["N"]}
        try:
            inp = build_input(sec, fo, fcpe, st)
            res: BoxGirderOutput = calculate_box_girder(inp)
        except Exception as e:  # noqa: BLE001 - dicatat, batch tetap berjalan
            errors.append(f"{sec.label} {fo['load']}: {e}")
            runs.append({**base, "status": "ERROR", "max_ratio": None,
                         "As_req": None, "As_prov": None, "error": str(e)})
            if full is not None:
                bf.merge(full, bf.error_rows(
                    bf.run_keys(sec.station, sec.elem, sec.part, fo, "ERROR"), str(e)))
            continue
        if full is not None:
            keys = bf.run_keys(sec.station, sec.elem, sec.part, fo, res.status)
            bf.merge(full, bf.flatten_run(keys, inp, res))
            if first:
                bf.merge(full, {"Tendon": bf.tendon_rows(
                    sec.station, sec.elem, sec.part, res)})
                first = False
        ratios = [c.ratio for c in res.checks]
        d = res.as_design
        runs.append({**base, "status": res.status,
                     "max_ratio": max(ratios) if ratios else 0.0,
                     "As_req": d.A_s_req if d else None,
                     "As_prov": d.A_s_prov if d else None, "error": "",
                     **_cap_fields(res)})
        for row in res.schedule:
            detail.append({**base, "zone": row.zone, "A_req": row.A_req,
                           "D": row.D, "s": row.spacing, "n": row.n,
                           "bundle": row.bundle,
                           "A_prov": row.A_prov, "status": row.status})
    return detail, runs, errors


def run_batch(sections: list[SectionData],
              forces: dict[tuple[int, str], list[dict]],
              fcpe: dict[tuple[int, str], dict], st: BatchSettings,
              progress: Callable[[int, int, str], None] | None = None,
              keys: set | None = None) -> BatchResult:
    """Hitung semua section x kombinasi lalu susun envelope per bagian."""
    detail, runs, errors, warns = [], [], [], []
    full: dict[str, list[dict]] = {}
    todo = [s for s in sections if keys is None or s.key in keys]
    for i, sec in enumerate(todo):
        low = low_fpe_tendons(sec, st)
        if low:
            ids = ", ".join(f"{t.id} ({t.f_pe:.0f} MPa)" for t in low)
            warns.append(f"{sec.label}: f_pe < 0.5 f_pu pada {ids} -> "
                         f"{LOW_FPE_POLICIES[st.low_fpe]}.")
        if not sec.tendons:
            warns.append(f"{sec.label}: tanpa tendon, dihitung sebagai beton "
                         "bertulang.")
        fo = forces.get(sec.key)
        if not fo:
            errors.append(f"{sec.label}: tidak ada data gaya.")
            continue
        if sec.tendons and sec.key not in fcpe:
            errors.append(f"{sec.label}: tidak ada data tegangan PR, f_cpe dihitung.")
        d, r, e = _run_section(sec, fo, fcpe.get(sec.key), st, full)
        detail += d
        runs += r
        errors += e
        if progress:
            progress(i + 1, len(todo), sec.label)
    det = pd.DataFrame(detail)
    run_df = pd.DataFrame(runs)
    env, gov = envelope(det, todo)
    return BatchResult(settings=st, sections=todo, detail=det, runs=run_df,
                       envelope=env, summary=summarize(env), governing=gov,
                       errors=errors, warnings=warns, full=full)


# ─── ENVELOPE ───────────────────────────────────────────────────────────────


def envelope(det: pd.DataFrame,
             sections: list[SectionData]) -> tuple[pd.DataFrame, dict]:
    """Envelope per section x zone: baris dengan kebutuhan terbesar.

    Mode spasi -> D terbesar; mode diameter -> s terkecil (otomatis dari baris
    kebutuhan terbesar). Juga kombinasi penentu tiap section (untuk laporan):
    kombinasi dengan jumlah rasio kebutuhan/envelope terbesar.
    """
    cols = ["station", "elem", "part", "zone", "A_req", "demand", "D", "s", "n",
            "bundle",
            "A_prov", "status", "load", "n_bad"]
    if det.empty:
        return pd.DataFrame(columns=cols), {}
    det = det.copy()
    det["demand"] = det.apply(_demand, axis=1)
    det["bad"] = ~det["status"].isin(["OK", "tidak perlu"])
    rows, gov = [], {}
    for sec in sections:
        sub = det[(det.elem == sec.elem) & (det.part == sec.part)]
        if sub.empty:
            continue
        env_dem = {}
        for zone, _ in ZONES:
            z = sub[sub.zone == zone]
            if z.empty:
                continue
            need = z[z.demand > 0]
            if need.empty:
                rows.append({"station": sec.station, "elem": sec.elem,
                             "part": sec.part, "zone": zone, "A_req": 0.0,
                             "demand": 0.0, "D": None, "s": None, "n": 0,
                             "bundle": 1,
                             "A_prov": 0.0, "status": "tidak perlu", "load": "",
                             "n_bad": 0})
                continue
            top = need.loc[need.demand.idxmax()]
            env_dem[zone] = top.demand
            rows.append({"station": sec.station, "elem": sec.elem, "part": sec.part,
                         "zone": zone, "A_req": top.A_req, "demand": top.demand,
                         "D": top.D, "s": top.s, "n": int(top.n),
                         "bundle": int(top.get("bundle", 1) or 1),
                         "A_prov": top.A_prov, "status": top.status,
                         "load": top.load, "n_bad": int(z.bad.sum())})
        # Kombinasi penentu section: jumlah rasio kebutuhan terhadap envelope
        score = {}
        for ld, z in sub.groupby("load"):
            score[ld] = sum(row.demand / env_dem[row.zone]
                            for row in z.itertuples() if env_dem.get(row.zone))
        if score:
            gov[sec.key] = max(score, key=score.get)
    return pd.DataFrame(rows, columns=cols), gov


def summarize(env: pd.DataFrame) -> pd.DataFrame:
    """Maksimum tiap bagian di seluruh stationing (+ section & kombinasi penentu)."""
    rows = []
    for zone, label in ZONES:
        z = env[(env.zone == zone) & (env.demand > 0)]
        if z.empty:
            continue
        top = z.loc[z.demand.idxmax()]
        rows.append({
            "zone": zone, "bagian": label, "A_req": top.A_req, "demand": top.demand,
            "D": top.D, "s": top.s, "n": top.n, "bundle": top.bundle,
            "A_prov": top.A_prov,
            "station": top.station, "elem": top.elem, "part": top.part,
            "load": top.load, "D_max": z.D.max(), "s_min": z.s.min(),
            "n_bad": int(z.n_bad.sum()),
        })
    return pd.DataFrame(rows)


def bars_text(D, s, n=None, zone: str = "", bundle=1) -> str:
    """Teks penulangan: 'n D-s' / 'n 2D-s' (longitudinal), 'k kaki D-s'
    (sengkang), atau 'D-s' (A_t pelat)."""
    if D is None or (isinstance(D, float) and math.isnan(D)):
        return "-"
    if zone == "stirrup" and n:
        return f"{int(n)}kaki D{D:.0f}-{s:.0f}"
    if zone in TRANSVERSE or not n:
        return f"D{D:.0f}-{s:.0f}"
    b = int(bundle) if bundle and not (isinstance(bundle, float)
                                        and math.isnan(bundle)) else 1
    return f"{int(n)} {b if b > 1 else ''}D{D:.0f}-{s:.0f}"


def envelope_wide(env: pd.DataFrame) -> pd.DataFrame:
    """Tabel lebar: satu baris per section, kolom 'n D-s' per bagian."""
    if env.empty:
        return pd.DataFrame()
    env = env.copy()
    env["bars"] = [bars_text(r.D, r.s, r.n, r.zone, getattr(r, "bundle", 1))
                   for r in env.itertuples()]
    wide = env.pivot_table(index=["station", "elem", "part"], columns="zone",
                           values="bars", aggfunc="first").reset_index()
    order = ["station", "elem", "part"] + [z for z, _ in ZONES if z in wide.columns]
    wide = wide[order].rename(columns=ZONE_LABEL)
    return wide.sort_values(["station", "elem", "part"]).fillna("-")


# ─── VERIFIKASI TULANGAN ENVELOPE TERPASANG ─────────────────────────────────


def installed_bars(res: BatchResult, sec: SectionData) -> dict:
    """Tulangan terpasang hasil envelope untuk satu section.

    A_s: maksimum A_s terpasang hasil desain per tanda momen (momen negatif ->
    pelat atas, positif -> pelat bawah); sengkang dan A_t pelat: D-s envelope.
    """
    runs = res.runs[(res.runs.elem == sec.elem) & (res.runs.part == sec.part)]
    As = {}
    for neg in (True, False):
        sub = runs[(runs.My < 0) == neg]["As_prov"].dropna()
        As[neg] = float(sub.max()) if not sub.empty else 0.0
    env = res.envelope[(res.envelope.elem == sec.elem)
                       & (res.envelope.part == sec.part)]
    bars = {}
    for zone, kd, ks in (("stirrup", "d_stirrup", "s"), ("at_top", "D_at", "s_at")):
        z = env[(env.zone == zone) & env.D.notna()]
        if not z.empty:
            bars[kd], bars[ks] = float(z.iloc[0].D), float(z.iloc[0].s)
            if zone == "stirrup" and z.iloc[0].n:
                bars["n_legs"] = int(z.iloc[0].n)
                bars["n_legs_max"] = max(int(z.iloc[0].n), res.settings.n_legs_max)
    return {"As": As, "bars": bars}


def verify_installed(res: BatchResult, forces: dict, fcpe: dict,
                     progress: Callable[[int, int, str], None] | None = None
                     ) -> pd.DataFrame:
    """Hitung ulang semua section x kombinasi dengan tulangan envelope terpasang.

    Mode cek (A_s input, sengkang & A_t envelope). Pemeriksaan "Resume
    tulangan" diabaikan karena tata letak pelat/web tidak diverifikasi di sini.
    Output lengkap tiap run disimpan di `res.installed_full`.
    """
    rows = []
    full: dict[str, list[dict]] = {}
    res.installed_full = full
    for i, sec in enumerate(res.sections):
        inst = installed_bars(res, sec)
        for fo in forces.get(sec.key, []):
            base = {"station": sec.station, "elem": sec.elem, "part": sec.part,
                    "load": fo["load"], "My": fo["My"]}
            try:
                inp = build_input(sec, fo, fcpe.get(sec.key), res.settings)
                data = inp.model_dump()
                data.update(inst["bars"])
                data.update({"As_mode": AsMode.GIVEN, "bar_mode": BarMode.CHECK,
                             "A_s": inst["As"][fo["My"] < 0]})
                inp_i = BoxGirderInput(**data)
                out = calculate_box_girder(inp_i)
            except Exception as e:  # noqa: BLE001
                rows.append({**base, "status": "ERROR", "max_ratio": None,
                             "error": str(e), **dict.fromkeys(CAP_KEYS)})
                bf.merge(full, bf.error_rows(
                    bf.run_keys(sec.station, sec.elem, sec.part, fo, "ERROR"), str(e)))
                continue
            checks = [c for c in out.checks
                      if not c.name.startswith("Resume tulangan")]
            ok = all(c.status == "OK" for c in checks)
            bf.merge(full, bf.flatten_run(
                bf.run_keys(sec.station, sec.elem, sec.part, fo,
                            "OK" if ok else "NOT OK"), inp_i, out))
            rows.append({**base, "status": "OK" if ok else "NOT OK",
                         "max_ratio": max((c.ratio for c in checks), default=0.0),
                         "error": "", "A_s": data["A_s"],
                         "stirrup": f"D{data['d_stirrup']:.0f}-{data['s']:.0f}",
                         **_cap_fields(out)})
        if progress:
            progress(i + 1, len(res.sections), sec.label)
    return pd.DataFrame(rows)
