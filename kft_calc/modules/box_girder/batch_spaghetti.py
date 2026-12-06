"""
Spaghetti plot batch box girder (matplotlib -> SVG).

- Gaya vs tahanan: garis tipis biru = gaya tiap kombinasi beban sepanjang
  station, merah tegas/putus = tahanan terfaktor maksimum/minimum antar
  kombinasi, hitam tipis = tahanan kombinasi penentu. Sumbu momen dibalik
  (momen negatif di atas, konvensi diagram momen).
- Rasio gaya/tahanan: setiap kombinasi dibagi tahanannya sendiri, batas tunggal
  1.0 (tahanan yang berbeda antar kombinasi tidak membingungkan).
- Per bagian tulangan: garis tipis = kebutuhan tiap kombinasi, garis tegas =
  tulangan terpasang (envelope), putus-putus = envelope kebutuhan.

Gaya grafik mengikuti repo box_girder_section_capacity (hanya tampilan): grid
mayor/minor putus-putus, tick mayor/minor, gaya biru transparan, tahanan merah,
section kritis = lingkaran ungu (gaya) dan silang hitam (tahanan).

SVG dibuat aman untuk `bytes("...")` di Typst (tanpa petik ganda, backslash,
baris baru); teks digambar sebagai path agar tidak bergantung font.
"""

from __future__ import annotations

import io
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import AutoMinorLocator, FuncFormatter  # noqa: E402

from kft_calc.modules.box_girder.batch import TRANSVERSE, ZONE_LABEL  # noqa: E402
from kft_calc.modules.box_girder.batch_figures import (  # noqa: E402
    CAP_KINDS,
    _per_station,
    capacity_by_station,
)

# Palet mengikuti repo referensi box_girder_section_capacity
C_LINE = "blue"  # gaya / kebutuhan tiap kombinasi
C_LINE_E = "darkorange"  # kombinasi berawalan E (gempa), dibedakan
C_CAP = "red"  # tahanan / tulangan terpasang
C_GOV = "black"  # tahanan kombinasi penentu
C_DEM = "navy"  # envelope gaya / kebutuhan
C_LIM = "green"  # ambang (0.25 phi T_cr)
C_BAD = "purple"  # section kritis: gaya
C_BAD_CAP = "black"  # section kritis: tahanan
C_ENV = C_CAP  # batas rasio 1.0
C_PROV = C_CAP
ALPHA_COMBO = 0.2
FIGSIZE = (12, 6.2)

plt.rcParams.update({
    "svg.fonttype": "path",
    "font.size": 10,
    "axes.titlesize": 13,
    "axes.labelsize": 11,
    "legend.fontsize": 8.5,
})


def typst_safe_svg(svg: str) -> str:
    """SVG matplotlib -> string aman untuk literal Typst `bytes("...")`."""
    svg = svg[svg.index("<svg"):]  # buang deklarasi XML/DOCTYPE
    return (svg.replace("\\", "/").replace('"', "'")
            .replace("\r", " ").replace("\n", " "))


def _to_svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight")
    plt.close(fig)
    return typst_safe_svg(buf.getvalue())


def _color(load: str) -> str:
    return C_LINE_E if str(load).upper().startswith("E") else C_LINE


def _combo_lines(ax, df: pd.DataFrame, col: str,
                 stations: list[float] | None = None,
                 fill: float | None = None) -> dict[str, int]:
    """Satu polyline tipis per kombinasi (I/J station sama -> |nilai| terbesar).

    stations + fill: station yang tidak memuat kombinasi tsb diisi `fill`
    (0 = tidak butuh tulangan) atau NaN (garis terputus).
    """
    counts: dict[str, int] = {}
    for load, z in df.groupby("load", sort=True):
        z = z.dropna(subset=[col])
        if z.empty:
            continue
        idx = z[col].abs().groupby(z.station).idxmax()
        ser = z.loc[idx].set_index("station")[col].sort_index()
        if stations is not None:
            ser = ser.reindex(stations)
            if fill is not None:
                ser = ser.fillna(fill)
        c = _color(load)
        ax.plot(ser.index, ser.values, lw=1.0, alpha=ALPHA_COMBO, color=c,
                zorder=1)
        counts[c] = counts.get(c, 0) + 1
    return counts


def _combo_legend(ax, counts: dict[str, int], extra: list) -> None:
    handles = list(extra)
    if counts.get(C_LINE):
        handles.append(plt.Line2D([], [], color=C_LINE, lw=1.0, alpha=0.5,
                                  label=f"kombinasi ({counts[C_LINE]})"))
    if counts.get(C_LINE_E):
        handles.append(plt.Line2D([], [], color=C_LINE_E, lw=1.0, alpha=0.6,
                                  label=f"kombinasi E / gempa ({counts[C_LINE_E]})"))
    # Di bawah sumbu: legenda di dalam plot bisa menutupi titik dekat batas
    # (mis. rasio ~1.0 di ujung station) pada data dengan banyak kombinasi.
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.12),
              ncol=min(len(handles), 3), fontsize=8.5)


def _finish(ax, ylabel: str, invert: bool = False) -> None:
    """Gaya sumbu referensi: grid mayor/minor putus-putus, tick mayor/minor."""
    ax.set_xlabel("Station")
    ax.set_ylabel(ylabel)
    ax.yaxis.set_major_formatter(FuncFormatter(
        lambda v, _: f"{v:,.0f}" if abs(v) >= 10 else f"{v:g}"))
    ax.grid(which="major", color="0.6", linestyle="--", linewidth=1)
    ax.grid(which="minor", color="0.8", linestyle="--", linewidth=0.8)
    ax.xaxis.set_minor_locator(AutoMinorLocator(5))
    ax.yaxis.set_minor_locator(AutoMinorLocator(5))
    ax.tick_params(which="major", width=1.5, length=8, labelsize=9)
    ax.tick_params(which="minor", width=1, length=4)
    # Label tick minor station (lebih rinci), kecil dan abu-abu
    ax.xaxis.set_minor_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.tick_params(axis="x", which="minor", labelsize=7, labelcolor="0.4")
    ax.set_axisbelow(True)
    ax.axhline(0, color="black", lw=0.5)
    ax.margins(x=0.01)
    if invert:
        ax.invert_yaxis()
    ax.figure.tight_layout()


# ─── GAYA vs TAHANAN ────────────────────────────────────────────────────────


def _capacity_line(runs: pd.DataFrame, kind: str,
                   stations: list[float]) -> pd.DataFrame:
    """Tahanan per station dari kombinasi penentu (rasio terbesar); station
    tanpa run (mis. tidak ada momen positif) diisi NaN agar garis terputus."""
    cap = capacity_by_station(runs, kind)
    if cap.empty:
        return cap
    return cap.set_index("station").reindex(stations).reset_index()


def demand_ratio(df: pd.DataFrame, kind: str) -> pd.Series:
    """|gaya| / |tahanan| tiap run terhadap tahanannya sendiri.

    Tahanan nol dengan gaya > 0 -> inf. Torsi T_u <= 0.25 phi T_cr boleh
    diabaikan (5.7.2.1) -> rasio 0.
    """
    _, dk, ck, _ = CAP_KINDS[kind]
    dem, cap = df[dk].abs(), df[ck].abs()
    ratio = pd.Series([d / c if c > 0 else (0.0 if d <= 0 else math.inf)
                       for d, c in zip(dem, cap)], index=df.index, dtype=float)
    if kind == "T":
        ratio[dem <= df["T_lim"].abs()] = 0.0
    return ratio


def _bad_markers(ax, df: pd.DataFrame, dk: str, ck: str, kind: str,
                 extra: list) -> None:
    """Section kritis gaya-tahanan: lingkaran ungu di gaya dan silang hitam di
    tahanan kombinasi yang sama, untuk setiap run dengan gaya > tahanannya."""
    bad = df.dropna(subset=[ck]).copy()
    bad["ratio"] = demand_ratio(bad, kind)
    bad = bad[bad.ratio > 1 + 1e-9]
    if bad.empty:
        return
    cap = bad[ck] if kind == "M" else bad[ck].abs()
    ax.scatter(bad.station, bad[dk], marker="o", s=50, color=C_BAD, zorder=5,
               label="_kritis_gaya")
    ax.scatter(bad.station, cap, marker="x", s=50, color=C_BAD_CAP, zorder=5,
               label="_kritis_tahanan")
    n = f"{len(bad)} run, {bad.station.nunique()} station"
    extra += [plt.Line2D([], [], marker="o", ls="", color=C_BAD,
                         label=f"section kritis: gaya > tahanannya ({n})"),
              plt.Line2D([], [], marker="x", ls="", color=C_BAD_CAP,
                         label="section kritis: tahanan kombinasi itu")]


def fig_spaghetti(runs: pd.DataFrame, kind: str, basis: str = "design") -> str:
    """Spaghetti gaya terfaktor (biru tipis) vs tahanan terfaktor: merah tegas
    = maksimum, merah putus = minimum antar kombinasi, hitam = kombinasi
    penentu. Sumbu momen dibalik (momen negatif di atas)."""
    title, dk, ck, unit = CAP_KINDS[kind]
    fig, ax = plt.subplots(figsize=FIGSIZE)
    df = runs.dropna(subset=[dk]).copy()
    if df.empty:
        ax.text(0.5, 0.5, "Tidak ada data", ha="center", transform=ax.transAxes)
        return _to_svg(fig)
    if kind != "M":
        df[dk] = df[dk].abs()
    counts = _combo_lines(ax, df, dk, sorted(df.station.unique()))
    extra: list = []
    sym = {"M": "φMn", "V": "φVn", "T": "φTn"}[kind]
    if kind == "M":  # tahanan per tanda momen
        parts = [("+", df[df[dk] > 0]), ("-", df[df[dk] < 0])]
    else:
        parts = [("", df)]
    all_st = sorted(df.station.unique())
    draw = "steps-mid" if basis == "installed" else "default"
    how = "terpasang" if basis == "installed" else "desain"
    shown: set[str] = set()
    for sign, sub in parts:
        cap = _capacity_line(sub, kind, all_st)
        if cap.empty or cap[ck].isna().all():
            continue
        # Tahanan berbeda antar kombinasi pada station yang sama: bergantung
        # pada N_u (phi M_n), kaki sengkang yang dipakai geser (phi T_n), dan
        # tulangan hasil desain tiap kombinasi pada basis desain.
        rng = sub.dropna(subset=[ck]).assign(c=lambda d: d[ck].abs())
        rng = rng.groupby("station").c.agg(["min", "max"]).reindex(all_st)
        sgn = -1.0 if (kind == "M" and sign == "-") else 1.0
        ax.plot(rng.index, sgn * rng["max"], lw=2, color=C_CAP, zorder=3,
                drawstyle=draw)
        if (rng["max"] - rng["min"]).abs().max() > 1e-6 * rng.abs().max().max():
            ax.plot(rng.index, sgn * rng["min"], lw=2, ls="--", color=C_CAP,
                    zorder=3, drawstyle=draw)
            shown.add("min")
        vals = cap[ck] if kind == "M" else cap[ck].abs()
        ax.plot(cap.station, vals, lw=1.2, color=C_GOV, zorder=4, drawstyle=draw)
        if kind == "T":
            ax.plot(cap.station, cap["T_lim"].abs(), lw=1.5, ls=":", color=C_LIM,
                    zorder=2)
            shown.add("lim")
    extra.append(plt.Line2D([], [], color=C_CAP, lw=2,
                            label=f"{sym} maksimum antar kombinasi ({how})"))
    if "min" in shown:
        extra.append(plt.Line2D([], [], color=C_CAP, lw=2, ls="--",
                                label=f"{sym} minimum antar kombinasi"))
    extra.append(plt.Line2D([], [], color=C_GOV, lw=1.2,
                            label=f"{sym} kombinasi penentu"))
    if "lim" in shown:
        extra.append(plt.Line2D([], [], color=C_LIM, lw=1.5, ls=":",
                                label="0.25 φTcr (torsi boleh diabaikan)"))
    _bad_markers(ax, df, dk, ck, kind, extra)
    _combo_legend(ax, counts, extra)
    ax.set_title(title.replace("phi ", "φ").replace("_u", "u").replace("_n", "n"))
    _finish(ax, f"{dk.replace('_', '')} ({unit})", invert=kind == "M")
    return _to_svg(fig)


def build_spaghetti_figures(runs: pd.DataFrame | None,
                            basis: str = "design") -> dict[str, str]:
    if runs is None or runs.empty:
        return {}
    return {k: fig_spaghetti(runs, k, basis) for k in CAP_KINDS}


# ─── RASIO GAYA / TAHANAN ───────────────────────────────────────────────────

RATIO_KINDS = {
    "M": ("Momen: rasio Mu / φMn tiap kombinasi", "|Mu| / φMn"),
    "V": ("Geser: rasio Vu / φVn tiap kombinasi", "|Vu| / φVn"),
    "T": ("Torsi: rasio Tu / φTn tiap kombinasi", "|Tu| / φTn"),
}


def ratio_ylim(ratio: pd.Series) -> float:
    """Batas atas sumbu: sedikit di atas rasio hingga terbesar, 1.25 .. 3.0."""
    finite = ratio[ratio.map(math.isfinite)]
    top = float(finite.max()) if not finite.empty else 0.0
    return min(max(1.25, math.ceil(top * 1.05 * 4) / 4), 3.0)


def fig_ratio(runs: pd.DataFrame, kind: str, basis: str = "design") -> str:
    """Rasio tiap kombinasi (tipis), rasio maksimum (tegas), batas 1.0."""
    title, ylabel = RATIO_KINDS[kind]
    _, dk, ck, _ = CAP_KINDS[kind]
    fig, ax = plt.subplots(figsize=FIGSIZE)
    how = "tulangan terpasang" if basis == "installed" else "desain per kombinasi"
    ax.set_title(f"{title} ({how})")
    df = runs.dropna(subset=[dk, ck]).copy()
    if df.empty:
        ax.text(0.5, 0.5, "Tidak ada data", ha="center", transform=ax.transAxes)
        return _to_svg(fig)
    df["ratio"] = demand_ratio(df, kind)
    top = ratio_ylim(df.ratio)
    df["shown"] = df.ratio.clip(upper=top)
    stations = sorted(df.station.unique())
    counts = _combo_lines(ax, df, "shown", stations)
    env = df.groupby("station").shown.max().reindex(stations)
    ax.plot(env.index, env.values, lw=2, color=C_DEM, zorder=3)
    ax.axhline(1.0, lw=2, color=C_ENV, zorder=2)
    extra = [plt.Line2D([], [], color=C_DEM, lw=2,
                        label="rasio maksimum semua kombinasi"),
             plt.Line2D([], [], color=C_ENV, lw=2,
                        label="batas 1.0 (di atasnya tidak OK)")]
    bad = df[df.ratio > 1 + 1e-9]
    inside, outside = bad[bad.ratio <= top], bad[bad.ratio > top]
    if not inside.empty:
        ax.scatter(inside.station, inside.shown, marker="o", s=50, color=C_BAD,
                   zorder=4)
    if not outside.empty:
        ax.scatter(outside.station, outside.shown, marker="o", s=50,
                   facecolors="white", edgecolors=C_BAD, linewidths=1.5,
                   zorder=5, clip_on=False)
    if not bad.empty:
        extra.append(plt.Line2D([], [], marker="o", ls="", color=C_BAD,
                                label=f"rasio > 1 ({len(bad)} run, "
                                      f"{bad.station.nunique()} station)"))
    if not outside.empty:
        zero = ", termasuk tahanan = 0" if (outside[ck].abs() == 0).any() else ""
        extra.append(plt.Line2D([], [], marker="o", ls="", mfc="white", mec=C_BAD,
                                label=f"di atas skala {top:g} "
                                      f"({len(outside)} run{zero})"))
    _combo_legend(ax, counts, extra)
    _finish(ax, ylabel)
    ax.set_ylim(0, top)
    return _to_svg(fig)


def build_ratio_figures(runs: pd.DataFrame | None,
                        basis: str = "design") -> dict[str, str]:
    if runs is None or runs.empty:
        return {}
    return {k: fig_ratio(runs, k, basis) for k in CAP_KINDS}


# ─── PER BAGIAN TULANGAN ────────────────────────────────────────────────────


def bar_label(D, s, n, zone: str, bundle=1) -> str:
    """Label plot: sengkang 'nD-s' (n kaki per web), bundle '2D-s', tunggal 'D-s'."""
    if D is None or (isinstance(D, float) and math.isnan(D)):
        return ""
    if zone == "stirrup":
        return f"{max(int(n or 2), 2)}D{D:.0f}-{s:.0f}"
    b = int(bundle) if bundle and not (isinstance(bundle, float)
                                        and math.isnan(bundle)) else 1
    return f"{b if b > 1 else ''}D{D:.0f}-{s:.0f}"


def fig_zone_spaghetti(detail: pd.DataFrame, env: pd.DataFrame, zone: str,
                       stations: list[float] | None = None) -> str:
    """Spaghetti kebutuhan per kombinasi + terpasang & envelope satu bagian.

    Tulangan transversal diplot sebagai q = A/s (mm²/mm) agar kombinasi dengan
    spasi berbeda dapat dibandingkan; longitudinal sebagai luas (mm²).
    """
    trans = zone in TRANSVERSE
    fig, ax = plt.subplots(figsize=FIGSIZE)
    z = detail[detail.zone == zone].copy() if not detail.empty else detail
    if z.empty or not (z.A_req > 0).any():
        ax.text(0.5, 0.5, "Tidak ada kebutuhan", ha="center", transform=ax.transAxes)
        ax.set_title(ZONE_LABEL.get(zone, zone))
        return _to_svg(fig)
    if trans:
        z["val"] = z.A_req / z.s.where(z.s > 0)
    else:
        z["val"] = z.A_req
    computed = sorted(detail.station.unique())  # station yang dihitung
    counts = _combo_lines(ax, z, "val", computed, fill=0.0)

    data = _per_station(env, zone, stations).dropna(subset=["A_req"])
    if trans:
        data["need"] = data.A_req / data.s.where(data.s > 0)
        data["prov"] = data.A_prov / data.s.where(data.s > 0)
    else:
        data["need"], data["prov"] = data.A_req, data.A_prov
    data = data.fillna({"need": 0.0, "prov": 0.0})
    ax.plot(data.station, data.need, lw=1.5, color=C_DEM, zorder=3)
    ax.plot(data.station, data.prov, lw=2.0, color=C_PROV, zorder=3,
            drawstyle="steps-post")
    bad = data[~data.status.isin(["OK", "tidak perlu", "tidak dihitung"])]
    if not bad.empty:
        ax.scatter(bad.station, bad.need, marker="o", s=50, color=C_BAD, zorder=4)
        ax.scatter(bad.station, bad.prov, marker="x", s=50, color=C_BAD_CAP,
                   zorder=4)

    # Label penulangan terpasang pada setiap perubahan
    prev, last_x = None, -math.inf
    ymax = float(max(data.prov.max(), data.need.max(), 1e-9))
    gap = (data.station.max() - data.station.min()) * 0.045
    for r in data.itertuples():
        lab = bar_label(r.D, r.s, r.n, zone, r.bundle)
        if lab and lab != prev and r.station - last_x >= gap:
            ax.annotate(lab, (r.station, r.prov), xytext=(1, 3),
                        textcoords="offset points", fontsize=8, color=C_PROV,
                        rotation=40, zorder=5)
            last_x = r.station
        prev = lab or None
    ax.set_ylim(0, ymax * 1.22)

    extra = [plt.Line2D([], [], color=C_PROV, lw=2.0, label="terpasang (envelope)"),
             plt.Line2D([], [], color=C_DEM, lw=1.5, label="envelope kebutuhan")]
    if not bad.empty:
        extra += [plt.Line2D([], [], marker="o", ls="", color=C_BAD,
                             label="status tidak OK: kebutuhan"),
                  plt.Line2D([], [], marker="x", ls="", color=C_BAD_CAP,
                             label="status tidak OK: terpasang")]
    _combo_legend(ax, counts, extra)
    ax.set_title(ZONE_LABEL.get(zone, zone).replace("A_l", "Aℓ").replace("A_t", "At"))
    _finish(ax, "A/s (mm²/mm, per batang)" if trans else "A (mm²)")
    return _to_svg(fig)


def build_zone_spaghetti(detail: pd.DataFrame, env: pd.DataFrame,
                         stations: list[float] | None = None) -> dict[str, str]:
    out = {}
    if detail is None or detail.empty:
        return out
    for zone in ZONE_LABEL:
        z = detail[(detail.zone == zone) & (detail.A_req > 0)]
        if not z.empty:
            out[zone] = fig_zone_spaghetti(detail, env, zone, stations)
    return out
