"""
Membuat gambar contoh untuk README box girder dari model SINTETIS.

Model contoh: box satu sel menerus dua bentang 2 x 50 m (pilar di x = 50 m),
gaya dari balok menerus beban merata dengan faktor per kombinasi, ditambah
kombinasi E (gempa) yang memperbesar geser dan torsi di dekat pilar. Data ini
hanya ilustrasi cara membaca plot, bukan data proyek.

Jalankan dari root repo:
    uv run python docs/box_girder/buat_gambar.py
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path

import pandas as pd

from kft_calc.modules.box_girder import batch_spaghetti as bs
from kft_calc.modules.box_girder.batch import (
    BatchSettings,
    read_fcpe,
    read_forces,
    read_properties,
    run_batch,
    verify_installed,
)
from kft_calc.modules.box_girder.batch_figures import (
    build_batch_figures,
    build_capacity_figures,
)

OUT = Path(__file__).parent / "img"
L = 50.0  # panjang bentang (m)
DX = 2.5  # jarak station (m)
W = 520.0  # beban merata dasar (kN/m)

# Penampang (mm) dan tendon: dua kelompok, profil parabola sederhana
GEO = dict(H=3000, b_top=11200, hf_top=400, b_bottom=6300, hf_bottom=400,
           bw=1200, be=250, A=9.46e6, Ao=1.58e7, Ph=17000, Sc_top=8.29e9,
           Sc_bottom=6.73e9, Ix=1.19e13)
APS = 9000.0  # mm2 per tendon, 4 tendon
FPE = 1100.0

COMBOS = {  # nama: (faktor beban merata, faktor torsi, aksial kN)
    "K1": (1.00, 1.0, 0.0), "K2": (0.95, 1.2, -500.0), "K3": (0.90, 0.8, 500.0),
    "K4": (0.85, 1.4, 0.0), "K5": (0.80, 0.6, -800.0), "K6": (0.75, 1.0, 800.0),
    "K7": (0.70, 1.6, 0.0), "K8": (0.65, 0.4, 0.0),
    "E1X": (0.55, 2.5, 0.0), "E1Y": (0.55, 4.0, 0.0),
}


def forces_at(x: float, f: float, ft: float, combo: str) -> tuple[float, float, float]:
    """M, V, T balok menerus 2 bentang, beban merata f W (kN, kN.m)."""
    w = f * W
    xs = x if x <= L else 2 * L - x
    sgn = 1.0 if x <= L else -1.0
    M = 3 / 8 * w * L * xs - w * xs**2 / 2
    V = sgn * (3 / 8 * w * L - w * xs)
    T = ft * (900.0 + 60.0 * xs)
    if combo.startswith("E"):  # gaya gempa terpusat di dekat pilar
        near = math.exp(-((x - L) / 4.0) ** 2)
        V += math.copysign((20000.0 if combo == "E1X" else 9000.0) * near, V)
        T += (14000.0 if combo == "E1X" else 22000.0) * near
    return M, V, T


def yp_at(x: float) -> float:
    """y_p dari serat atas: 2650 mm di lapangan, 350 mm di atas pilar."""
    xs = x if x <= L else 2 * L - x
    u = xs / L
    low, top = 2650.0, 350.0
    return top + (low - top) * (4 * u * (1 - u)) ** 0.7 if 0 < u < 1 else (
        1500.0 if u == 0 else top)


def build_csv() -> tuple[str, str, str]:
    props, forces, sig = [], [], []
    tids = ["T1", "T2", "T3", "T4"]
    xps = [-2600, -2000, 2000, 2600]
    head = ",".join(["Station", "Elem", "Part", *GEO] + [
        f"{k} {t}" for t in tids for k in ("Aps", "yp", "xp", "fpe")])
    n_el = int(2 * L / DX)
    yc = GEO["Ix"] / GEO["Sc_top"]
    for e in range(1, n_el + 1):
        for part, x in ((f"I[{e}]", (e - 1) * DX), (f"J[{e + 1}]", e * DX)):
            yp = yp_at(x)
            tend = []
            for t, xp in zip(tids, xps):
                tend += [APS, yp, xp, FPE]
            props.append(",".join(map(str, [x, e, part, *GEO.values(), *tend])))
            P = 4 * APS * FPE  # N
            ecc = yp - yc  # mm, positif di bawah titik berat
            top = (-P / GEO["A"] + P * ecc / GEO["Sc_top"]) * 1000  # kN/m2
            bot = (-P / GEO["A"] - P * ecc / GEO["Sc_bottom"]) * 1000
            for pos, s in (("Pos-1", top), ("Pos-2", top), ("Pos-3", bot),
                           ("Pos-4", bot)):
                sig.append(f"{e},PR,{part},{pos},{s:.1f}")
            for c, (f, ft, n) in COMBOS.items():
                M, V, T = forces_at(x, f, ft, c)
                forces.append(f"{e},{c},{part},{n},0,{V:.1f},{T:.1f},{M:.1f},0")
    sig_col = "Sig-xx(Summation)(kN/m²)"
    return (head + "\n" + "\n".join(props),
            "Elem,Load,Part,Axial(kN),Shear-y(kN),Shear-z(kN),Torsion(kN·m),"
            "Moment-y(kN·m),Moment-z(kN·m)\n" + "\n".join(forces),
            f"Elem,Load,Part,SectionPosition,{sig_col}\n" + "\n".join(sig))


def save_png(name: str, make) -> None:
    """Jalankan pembuat figure matplotlib dan simpan sebagai PNG."""
    def grab(fig):
        fig.savefig(OUT / name, dpi=110, bbox_inches="tight", facecolor="white")
        bs.plt.close(fig)
        return ""
    orig = bs._to_svg
    bs._to_svg = grab
    try:
        make()
    finally:
        bs._to_svg = orig


def save_svg(name: str, svg: str) -> None:
    (OUT / name).write_text(svg, encoding="utf-8")


def save_sheet_png(name: str, res, title_part: str) -> None:
    """Satu halaman PDF lembar gambar (kop teknik) sebagai PNG."""
    import typst

    from kft_calc import BASE_TEMPLATE, OutputFormat
    from kft_calc.modules.box_girder.batch_sheets import sheets_context, sheets_pdf

    hdr = {"project": "Contoh sintetis — box girder 2 x 50 m", "client": "Klien",
           "revision": "A"}
    titles = [s["title"] for s in sheets_context(res, hdr, "installed")["sheets"]]
    page = next(i for i, ti in enumerate(titles) if title_part in ti)
    tmp = BASE_TEMPLATE.parent / "_contoh_lembar.typ"
    typ = sheets_pdf(res, hdr, "installed", OutputFormat.TYP).decode()
    # Gambar dokumentasi tanpa logo perusahaan (logo tidak ikut repo publik)
    typ = re.sub(r'#image\("[^"]+", width: 100%, height: 7mm, fit: "contain"\)',
                 "#lab[kft-calc]", typ)
    tmp.write_text(typ, encoding="utf-8")
    try:
        pngs = typst.compile(str(tmp), format="png", ppi=110)
    finally:
        tmp.unlink()
    (OUT / name).write_bytes(pngs[page])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    p, f, s = build_csv()
    secs = read_properties(pd.read_csv(io.StringIO(p)))
    forces = read_forces(pd.read_csv(io.StringIO(f)))
    fcpe = read_fcpe(pd.read_csv(io.StringIO(s)))
    st = BatchSettings(fc=50, phi_flexure_max=0.9, phi_v=0.75, phi_c=0.75,
                       segment_type="segmental_cip", shear_procedure="segmental",
                       s_slab_bar=100, s_web_bar=100, s=100, s_at=100)
    res = run_batch(secs, forces, fcpe, st)
    res.installed = verify_installed(res, forces, fcpe)
    stations = [sec.station for sec in res.sections]

    zone = build_batch_figures(res.envelope, "spacing", stations)
    save_svg("diagram_bagian_sengkang.svg", zone["stirrup"])
    save_png("spaghetti_bagian_sengkang.png", lambda: bs.fig_zone_spaghetti(
        res.detail, res.envelope, "stirrup", stations))
    save_svg("penentu_torsi.svg", build_capacity_figures(res.installed)["T"])
    save_png("spaghetti_momen.png",
             lambda: bs.fig_spaghetti(res.installed, "M", "installed"))
    save_png("spaghetti_torsi.png",
             lambda: bs.fig_spaghetti(res.installed, "T", "installed"))
    save_png("rasio_torsi.png", lambda: bs.fig_ratio(res.installed, "T", "installed"))
    save_png("rasio_geser.png", lambda: bs.fig_ratio(res.runs, "V", "design"))
    save_sheet_png("lembar_sengkang.png", res, "SENGKANG WEB")

    bad = res.installed[res.installed.status != "OK"]
    print(f"{len(res.runs)} run, terpasang tidak OK: {len(bad)} "
          f"di station {sorted(bad.station.unique())}")


if __name__ == "__main__":
    main()
