"""
Plot SVG hasil batch: kebutuhan dan penulangan tiap bagian sepanjang stationing.

Memakai builder `_Svg` dari figures.py (tanpa dependensi baru). SVG aman
disisipkan ke Typst (kutip tunggal, tanpa backslash/baris baru).

Gaya grafik mengikuti repo box_girder_section_capacity (hanya tampilan), sama
dengan plot matplotlib di batch_spaghetti.py: bingkai hitam, grid mayor/minor
putus-putus, tick mayor/minor, kebutuhan/gaya biru tua, terpasang/tahanan merah,
status tidak OK = lingkaran ungu (dan silang hitam di tahanan).
"""

from __future__ import annotations

import math

import pandas as pd

from kft_calc.modules.box_girder.batch import TRANSVERSE, ZONE_LABEL
from kft_calc.modules.box_girder.figures import C_GREY, INK, _Svg

C_REQ = "#000080"  # kebutuhan / gaya (navy)
C_PROV = "#ff0000"  # terpasang / tahanan (merah)
C_BAR = C_PROV
C_LIM = "#008000"  # ambang 0.25 phi T_cr (hijau)
C_BAD = "#800080"  # status tidak OK: lingkaran ungu
C_AXIS = "#000000"
C_GRID = "#999999"  # grid mayor (0.6)
C_GRID_MINOR = "#cccccc"  # grid minor (0.8)
TITLE_SIZE = 13
C_VN = "#e65100"  # V_n,maks terlampaui: belah ketupat oranye + pita latar
C_VN_BAND = "#fff3e0"
C_MINOR_LABEL = "#666666"  # label tick minor station
VN_TAG = "V_n,maks"  # potongan teks status sengkang dari core


def _nice_step(span: float, n: int = 5) -> float:
    if span <= 0:
        return 1.0
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _per_station(env: pd.DataFrame, zone: str,
                 stations: list[float] | None = None) -> pd.DataFrame:
    """Satu baris per station (maksimum I/J pada station yang sama).

    Station yang dihitung tetapi tidak punya baris bagian ini (mis. torsi
    diabaikan) diisi kebutuhan nol dengan status "tidak perlu"; station yang
    tidak dihitung sama sekali berstatus "tidak dihitung".
    """
    z = env[env.zone == zone]
    top = {}
    if not z.empty:
        z = z.sort_values(["station", "demand"])
        top = {r["station"]: r for r in z.to_dict("records")}
    computed = set(env.station)
    rows = []
    for sta in sorted(computed | set(stations or [])):
        if sta in top:
            rows.append(top[sta])
            continue
        zero = 0.0 if sta in computed else float("nan")
        rows.append({
            "station": sta, "A_req": zero, "A_prov": zero, "demand": zero,
            "D": float("nan"), "s": float("nan"), "n": 0, "bundle": 1,
            "status": "tidak perlu" if sta in computed else "tidak dihitung",
        })
    cols = ["station", "A_req", "A_prov", "demand", "D", "s", "n", "bundle", "status"]
    out = pd.DataFrame(rows, columns=cols)
    out["n"] = pd.to_numeric(out["n"], errors="coerce").fillna(0).astype(int)
    out["bundle"] = pd.to_numeric(out["bundle"], errors="coerce").fillna(1).astype(int)
    return out


def _bar_label(D: float, bundle: int) -> str:
    """Teks batang: "D25" tunggal, "2D32" bundle dua batang."""
    return f"{bundle}D{D:.0f}" if bundle > 1 else f"D{D:.0f}"


def _bundle_marker(s: _Svg, x: float, y: float, color: str) -> None:
    """Dua lingkaran berdempet = bundle 2 batang (5.10.3.1.5)."""
    s.circle(x - 2.0, y, 2.0, color)
    s.circle(x + 2.0, y, 2.0, color)


def _vn_marker(s: _Svg, x: float, y: float, r: float = 4.6) -> None:
    """Belah ketupat oranye: V_u/phi > V_n,maks (perbesar penampang)."""
    s.poly([(x, y - r), (x + r, y), (x, y + r), (x - r, y)],
           fill=C_VN, stroke="white", width=0.6)


def _bad_marker(s: _Svg, x: float, y: float, r: float = 4.6) -> None:
    """Lingkaran ungu berpusat di (x, y) untuk status tidak OK."""
    s.circle(x, y, r, C_BAD, "white")


def _x_marker(s: _Svg, x: float, y: float, r: float = 4.0) -> None:
    """Silang hitam: tahanan kombinasi yang gagal (section kritis)."""
    s.line(x - r, y - r, x + r, y + r, C_AXIS, 1.4)
    s.line(x - r, y + r, x + r, y - r, C_AXIS, 1.4)


def _frame(s: _Svg, left: float, top: float, pw: float, h: float) -> None:
    """Bingkai panel hitam (di atas data agar tepi tegas)."""
    s.rect(left, top, pw, h, fill="none", stroke=C_AXIS, width=1.0)


def _grid_y(s: _Svg, left: float, pw: float, values: list[float], Y,
            step: float) -> None:
    """Grid horizontal mayor (tiap step) dan minor (step/5), tick di kiri."""
    if len(values) > 1:
        lo, hi = min(values), max(values)
        k, v = 0, lo
        while v <= hi + 1e-9:
            if k % 5:
                s.line(left, Y(v), left + pw, Y(v), C_GRID_MINOR, 0.5, dash="3 3")
                s.line(left - 3.5, Y(v), left, Y(v), C_AXIS, 0.8)
            k += 1
            v = lo + k * step / 5
    for v in values:
        s.line(left, Y(v), left + pw, Y(v), C_GRID, 0.8, dash="5 3")
        s.line(left - 7, Y(v), left, Y(v), C_AXIS, 1.4)


def _x_ticks(x_min: float, x_max: float) -> tuple[float, list[float]]:
    xs = _nice_step(x_max - x_min, 9)
    t = math.ceil(x_min / xs) * xs
    out = []
    while t <= x_max + 1e-9:
        out.append(t)
        t += xs
    return xs, out


def _grid_x(s: _Svg, X, xs: float, ticks: list[float], y_top: float,
            y_bot: float, x_min: float, x_max: float) -> None:
    """Grid tegak mayor/minor dan tick di bawah panel."""
    if ticks:
        k, v = 0, ticks[0] - xs
        while v <= x_max + 1e-9:
            if k % 5 and v >= x_min - 1e-9:
                s.line(X(v), y_top, X(v), y_bot, C_GRID_MINOR, 0.5, dash="3 3")
                s.line(X(v), y_bot, X(v), y_bot + 3.5, C_AXIS, 0.8)
            k += 1
            v = ticks[0] - xs + k * xs / 5
    for v in ticks:
        s.line(X(v), y_top, X(v), y_bot, C_GRID, 0.8, dash="5 3")
        s.line(X(v), y_bot, X(v), y_bot + 7, C_AXIS, 1.4)


def _x_labels(s: _Svg, X, xs: float, ticks: list[float], y: float,
              x_min: float, x_max: float) -> None:
    """Label station: mayor (9 pt) dan minor (7 pt abu, tiap xs/5) bila muat."""
    for v in ticks:
        s.text(X(v), y + 19, f"{v:g}", "middle", 9, INK)
    if not ticks:
        return
    step = xs / 5
    labels = []
    k, v = 0, ticks[0] - xs
    while v <= x_max + 1e-9:
        if k % 5 and v >= x_min - 1e-9:
            labels.append(round(v, 6))
        k += 1
        v = ticks[0] - xs + k * step
    widest = max((len(f"{v:g}") for v in labels), default=0) * 4.2 + 4
    if not labels or X(x_min + step) - X(x_min) < widest:  # terlalu rapat
        return
    for v in labels:
        s.text(X(v), y + 18.5, f"{v:g}", "middle", 7, C_MINOR_LABEL)


REASON_NOTE = {  # keterangan singkat penyebab status tidak OK
    "spasi < minimum": "spasi bersih < minimum 5.10.3.1.2, luas cukup",
    "s > s_max": "spasi > s_maks",
}


def bad_reasons(data: pd.DataFrame, max_sta: int = 10) -> list[str]:
    """Baris keterangan "status: station ..." untuk status tidak OK (bukan V_n,maks).

    Penanda ungu tidak selalu berarti luas kurang; mis. "spasi < minimum" berarti
    luas terpasang cukup tetapi jarak bersih antar batang/bundle kurang.
    """
    st = data.status.astype(str)
    bad = data[~st.isin(["OK", "tidak perlu", "tidak dihitung"])
               & ~st.str.contains(VN_TAG, regex=False)]
    lines = []
    for status, grp in bad.groupby("status", sort=False):
        stas = [f"{v:g}" for v in grp.station]
        more = len(stas) - max_sta
        txt = ", ".join(stas[:max_sta]) + (f", +{more} lagi" if more > 0 else "")
        note = REASON_NOTE.get(str(status))
        head = f"{status} ({note})" if note else str(status)
        lines.append(f"Tidak OK - {head}: Sta {txt}")
    return lines


def fig_zone(env: pd.DataFrame, zone: str, mode: str, width: float = 760.0,
             stations: list[float] | None = None) -> str:
    """Plot satu bagian: A_perlu & A_terpasang (atas) dan batang atau s (bawah).

    Sengkang ditulis "nD" (n kaki per web x D, mis. 2D32, 4D32); bundle 2
    batang longitudinal digambar dua lingkaran berdempet, label "2D25".
    """
    data = _per_station(env, zone, stations)
    trans = zone in TRANSVERSE
    legs = zone == "stirrup"
    unit = "mm² per batang" if trans else "mm²"
    left, right, top = 70.0, 20.0, 48.0
    h1, gap = 170.0, 34.0
    h2 = (170.0 if legs else 110.0) if mode == "spacing" else 80.0
    reasons = bad_reasons(data)
    height = top + h1 + gap + h2 + 50 + 13 * len(reasons)
    s = _Svg(width, height)
    s.text(width / 2, 20, ZONE_LABEL.get(zone, zone), "middle", TITLE_SIZE, INK)
    if data.empty or not (data.A_req > 0).any():
        s.text(width / 2, height / 2, "Tidak ada kebutuhan", "middle", 10, C_GREY)
        return s.render()

    x_min, x_max = float(data.station.min()), float(data.station.max())
    if x_max <= x_min:
        x_max = x_min + 1.0
    pw = width - left - right

    def X(x: float) -> float:
        return left + (x - x_min) / (x_max - x_min) * pw

    rows = list(data.itertuples())
    pairs = list(zip(rows, rows[1:]))
    xs, xticks = _x_ticks(x_min, x_max)

    # ── Panel 1: luas perlu dan terpasang ──
    y_hi = max(float(data.A_req.max()), float(data.A_prov.max()), 1.0)
    step = _nice_step(y_hi)
    y_top = math.ceil(y_hi / step) * step
    y0 = top + h1

    def Y1(v: float) -> float:
        return y0 - v / y_top * h1

    yt = []
    v = 0.0
    while v <= y_top + 1e-9:
        yt.append(v)
        s.text(left - 9, Y1(v) + 4, f"{v:,.0f}", "end", 9, INK)
        v += step
    s.text(16, top + h1 / 2, f"A ({unit})", "middle", 9.5, INK, rotate=-90)

    # Pita latar station dengan V_n,maks terlampaui (tambah kaki tidak menolong)
    vn = data.status.astype(str).str.contains(VN_TAG, regex=False)
    if vn.any():
        sts = list(data.station)
        for i in [i for i, flag in enumerate(vn) if flag]:
            xa = X((sts[i - 1] + sts[i]) / 2) if i > 0 else X(sts[i])
            xb = X((sts[i] + sts[i + 1]) / 2) if i + 1 < len(sts) else X(sts[i])
            s.rect(xa, top, max(xb - xa, 1.0), h1, fill=C_VN_BAND, stroke="none",
                   width=0)
    _grid_y(s, left, pw, yt, Y1, step)
    _grid_x(s, X, xs, xticks, top, y0, x_min, x_max)

    # Garis hanya di antara station yang dihitung (tidak melompati celah data)
    joined = [(a, b) for a, b in pairs
              if not (pd.isna(a.A_req) or pd.isna(b.A_req))]
    for a, b in joined:
        s.line(X(a.station), Y1(a.A_prov), X(b.station), Y1(a.A_prov), C_PROV, 2.0)
        s.line(X(b.station), Y1(a.A_prov), X(b.station), Y1(b.A_prov), C_PROV, 2.0)
    for a, b in joined:
        s.line(X(a.station), Y1(a.A_req), X(b.station), Y1(b.A_req), C_REQ, 1.5)
    for r in rows:
        if pd.isna(r.A_req):  # tidak dihitung
            s.text(X(r.station), y0 - 3, "×", "middle", 9, C_GREY)
        elif r.A_req <= 0:
            s.circle(X(r.station), Y1(0.0), 2.2, "white", C_GREY)
        else:
            bad = r.status not in ("OK", "tidak perlu")
            if VN_TAG in str(r.status):
                _vn_marker(s, X(r.station), Y1(r.A_req))
            elif bad:
                _bad_marker(s, X(r.station), Y1(r.A_req))
                _x_marker(s, X(r.station), Y1(r.A_prov))
            else:
                s.circle(X(r.station), Y1(r.A_req), 2.2, C_REQ)
    _frame(s, left, top, pw, h1)

    # ── Panel 2: D (mode spasi) atau s (mode diameter) ──
    key, lab = ("D", "batang") if mode == "spacing" else ("s", "s (mm)")
    if key == "D":
        # Posisi tegak setara luas: bundle d_eq = sqrt(n) D (5.10.3.1.5);
        # sengkang n kaki per web setara sqrt(n/2) D terhadap 2 kaki.
        mult = (data.n.clip(lower=2) / 2.0) if legs else data.bundle.clip(lower=1)
        data["Dplot"] = data.D * mult ** 0.5
        rows = list(data.itertuples())
        pairs = list(zip(rows, rows[1:]))
        key = "Dplot"
    vals = data[key].dropna()
    y20 = y0 + gap + h2
    _grid_x(s, X, xs, xticks, y0 + gap, y20, x_min, x_max)
    s.text(16, y0 + gap + h2 / 2, lab, "middle", 9.5, INK, rotate=-90)
    if not vals.empty:
        lo, hi = float(vals.min()), float(vals.max())
        if hi - lo < 1e-9:
            lo, hi = lo - 10, hi + 10
        pad = (hi - lo) * 0.15

        def Y2(val: float) -> float:
            return y20 - (val - (lo - pad)) / ((hi + pad) - (lo - pad)) * h2

        if key == "Dplot":
            ticks = {(round(float(r.Dplot), 1),
                      f"{max(int(r.n), 2)}D{r.D:.0f}" if legs
                      else _bar_label(r.D, int(r.bundle)))
                     for r in rows if not pd.isna(r.Dplot)}
        else:
            ticks = {(tk, f"{tk:.0f}") for tk in set(vals.round(0))}
        last_y = None
        for tick, tl in sorted(ticks):
            s.line(left, Y2(tick), left + pw, Y2(tick), C_GRID, 0.8, dash="5 3")
            s.line(left - 7, Y2(tick), left, Y2(tick), C_AXIS, 1.4)
            if last_y is None or last_y - Y2(tick) >= 11:  # lewati label rapat
                s.text(left - 9, Y2(tick) + 4, tl, "end", 9, INK)
                last_y = Y2(tick)
        for a, b in pairs:  # terputus bila salah satu tidak butuh tulangan
            va, vb = getattr(a, key), getattr(b, key)
            if pd.isna(va) or pd.isna(vb):
                continue
            s.line(X(a.station), Y2(va), X(b.station), Y2(va), C_BAR, 2.0)
            s.line(X(b.station), Y2(va), X(b.station), Y2(vb), C_BAR, 1.2)
        prev = None
        placed: list[tuple[float, float, float]] = []  # (x0, x1, y) label

        def put_label(x: float, y: float, txt: str) -> None:
            """Label di atas titik; pindah ke bawah bila menabrak label lain."""
            w = 4.6 * len(txt)
            if x + w > left + pw:  # jangan keluar tepi kanan
                x = left + pw - w - 2
            for yy in (y - 4, y + 11):
                if all(x >= x1 + 2 or x + w <= x0 - 2 or abs(yy - y1) >= 9
                       for x0, x1, y1 in placed):
                    break
            s.text(x, yy, txt, "start", 8, C_BAR)
            placed.append((x, x + w, yy))

        for r in rows:
            val = getattr(r, key)
            if pd.isna(val):
                prev = None
                continue
            bun = int(r.bundle)
            if bun > 1:
                _bundle_marker(s, X(r.station), Y2(val), C_BAR)
            else:
                s.circle(X(r.station), Y2(val), 1.8, C_BAR)
            n_leg = int(r.n) if legs and r.n > 0 else 0
            cur = (round(float(val), 3), bun, n_leg)
            if prev is None or cur != prev:
                if legs:  # sengkang: jumlah kaki per web x D, mis. 2D32, 4D32
                    bar = f"{max(n_leg, 2)}D{r.D:.0f}"
                    txt = bar if key == "Dplot" else f"{val:.0f} ({bar})"
                else:
                    txt = _bar_label(r.D, bun) if key == "Dplot" else f"{val:.0f}"
                    if key == "s" and bun > 1:
                        txt += f" ({bun}D)"
                put_label(X(r.station) + 3, Y2(val), txt)
            prev = cur

    _frame(s, left, y0 + gap, pw, h2)
    # Sumbu x (station)
    _x_labels(s, X, xs, xticks, y20, x_min, x_max)
    s.text(left + pw / 2, y20 + 36, "Station", "middle", 10, INK)
    for k, line in enumerate(reasons):  # penyebab penanda ungu
        _bad_marker(s, left + 4, y20 + 52 + 13 * k, r=3.6)
        s.text(left + 12, y20 + 55 + 13 * k, line, "start", 8, C_BAD)
    if (data.bundle > 1).any():  # keterangan bundle di celah atas panel 2
        bx = left + pw - 150
        _bundle_marker(s, bx, y0 + gap - 10, C_BAR)
        s.text(bx + 8, y0 + gap - 7, "bundle 2 batang (2D)", "start", 8, C_BAR)

    # Legenda (di atas panel agar tidak menimpa data)
    lx, ly = left + 8, 35.0
    s.line(lx, ly, lx + 18, ly, C_REQ, 1.5)
    s.text(lx + 22, ly + 3, "perlu (envelope)", "start", 8, C_REQ)
    s.line(lx + 135, ly, lx + 153, ly, C_PROV, 2.0)
    s.text(lx + 157, ly + 3, "terpasang", "start", 8, C_PROV)
    _bad_marker(s, lx + 245, ly)
    s.text(lx + 253, ly + 3, "status tidak OK", "start", 8, C_BAD)
    s.circle(lx + 370, ly, 2.2, "white", C_GREY)
    s.text(lx + 376, ly + 3, "tidak perlu", "start", 8, C_GREY)
    if (data.status == "tidak dihitung").any():
        s.text(lx + 460, ly + 3, "× tidak dihitung", "start", 8, C_GREY)
    if vn.any():
        vx = left + pw - 168
        s.rect(vx - 7, ly - 6, 14, 12, fill=C_VN_BAND, stroke="none", width=0)
        _vn_marker(s, vx, ly)
        s.text(vx + 10, ly + 3, "V_n,maks terlampaui", "start", 8, C_VN)
        s.text(left + pw - 4, top + 12,
               "perbesar penampang (tambah kaki tidak menolong)", "end", 7.5, C_VN)
    return s.render()


def build_batch_figures(env: pd.DataFrame, mode: str,
                        stations: list[float] | None = None) -> dict[str, str]:
    """Plot SVG semua bagian yang memiliki kebutuhan di envelope.

    stations: seluruh station yang diminta (agar celah data terlihat).
    """
    out = {}
    for zone in ZONE_LABEL:
        z = env[(env.zone == zone) & (env.demand > 0)]
        if not z.empty:
            out[zone] = fig_zone(env, zone, mode, stations=stations)
    return out


# ─── PLOT GAYA vs KAPASITAS ─────────────────────────────────────────────────

CAP_KINDS = {
    "M": ("Momen: M_u dan phi M_n", "M_u", "phi_M_n", "kN·m"),
    "V": ("Geser: V_u dan phi V_n (seluruh box)", "V_u", "phi_V_n", "kN"),
    "T": ("Torsi: T_u dan phi T_n", "T_u", "phi_T_n", "kN·m"),
}


def capacity_by_station(runs: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Per station: kombinasi penentu (rasio gaya/kapasitas terbesar, I/J)."""
    _, dk, ck, _ = CAP_KINDS[kind]
    df = runs.dropna(subset=[dk, ck]).copy()
    if df.empty:
        return df
    dem, cap = df[dk].abs(), df[ck].abs()
    df["ratio"] = [d / c if c > 0 else (0.0 if d <= 0 else float("inf"))
                   for d, c in zip(dem, cap)]
    if kind == "T":
        # T_u <= 0.25 phi T_cr: torsi boleh diabaikan (5.7.2.1), rasio = T_u/T_lim
        lim = df["T_lim"].abs()
        df["ratio"] = [d / tl if (d <= tl and tl > 0) else r
                       for d, tl, r in zip(dem, lim, df["ratio"])]
    df = df.sort_values(["station", "ratio"])
    return df.groupby("station", as_index=False).last()


def fig_capacity(runs: pd.DataFrame, kind: str, width: float = 760.0) -> str:
    """Plot gaya terfaktor vs tahanan terfaktor sepanjang stationing.

    Momen: kombinasi penentu dicari terpisah untuk momen positif dan negatif
    (dua garis), karena satu station bisa memuat keduanya dari kombinasi
    berbeda; satu kombinasi penentu per station akan menyembunyikan salah
    satu tanda. Garis terputus di station tanpa momen bertanda tersebut.
    """
    title, dk, ck, unit = CAP_KINDS[kind]
    if kind == "M" and dk in runs:
        groups = [capacity_by_station(runs[runs[dk] > 0], kind),
                  capacity_by_station(runs[runs[dk] < 0], kind)]
        groups = [g for g in groups if not g.empty]
    else:
        groups = [capacity_by_station(runs, kind)]
    data = pd.concat(groups) if groups else pd.DataFrame()
    left, right, top, h = 78.0, 20.0, 48.0, 230.0
    height = top + h + 50
    s = _Svg(width, height)
    s.text(width / 2, 20, title.replace("phi ", "φ"), "middle", TITLE_SIZE, INK)
    if data.empty:
        s.text(width / 2, height / 2, "Tidak ada data", "middle", 10, C_GREY)
        return s.render()
    x_min, x_max = float(data.station.min()), float(data.station.max())
    if x_max <= x_min:
        x_max = x_min + 1.0
    pw = width - left - right

    def X(x: float) -> float:
        return left + (x - x_min) / (x_max - x_min) * pw

    vals = list(data[dk]) + list(data[ck]) + [0.0]
    if kind == "T":
        vals += list(data["T_lim"].dropna())
    finite = [v for v in vals if math.isfinite(v)]
    lo, hi = min(finite), max(finite)
    step = _nice_step(hi - lo if hi > lo else abs(hi) or 1.0)
    lo = math.floor(lo / step) * step
    hi = math.ceil(hi / step) * step
    if hi <= lo:
        hi = lo + step
    y0 = top + h

    flip = kind == "M"  # sumbu momen dibalik: momen negatif di atas

    def Y(v: float) -> float:
        frac = (v - lo) / (hi - lo)
        return top + frac * h if flip else y0 - frac * h

    yt = []
    v = lo
    while v <= hi + 1e-9:
        yt.append(v)
        s.text(left - 9, Y(v) + 4, f"{v:,.0f}", "end", 9, INK)
        v += step
    xs, xticks = _x_ticks(x_min, x_max)
    _grid_y(s, left, pw, yt, Y, step)
    _grid_x(s, X, xs, xticks, top, y0, x_min, x_max)
    if lo < 0 < hi:
        s.line(left, Y(0.0), left + pw, Y(0.0), C_AXIS, 0.6)
    s.text(16, top + h / 2, f"({unit})", "middle", 9.5, INK, rotate=-90)

    # Pasangan titik berurutan per kelompok tanda; tidak menyambung bila ada
    # station yang dihitung di antaranya (tanda momen itu tidak ada di sana).
    order = {st_: i for i, st_ in enumerate(sorted(runs.station.unique()))}
    rows, pairs = [], []
    for g in groups:
        gr = list(g.sort_values("station").itertuples())
        rows += gr
        pairs += [(a, b) for a, b in zip(gr, gr[1:])
                  if order[b.station] - order[a.station] == 1]
    if kind == "T":  # ambang torsi 0.25 phi T_cr
        for a, b in pairs:
            s.line(X(a.station), Y(a.T_lim), X(b.station), Y(b.T_lim), C_LIM, 1.4,
                   dash="2 3")
    for a, b in pairs:
        s.line(X(a.station), Y(getattr(a, ck)), X(b.station), Y(getattr(b, ck)),
               C_PROV, 2.0)
    for a, b in pairs:
        s.line(X(a.station), Y(getattr(a, dk)), X(b.station), Y(getattr(b, dk)),
               C_REQ, 1.5)
    for r in rows:
        x, yd = X(r.station), Y(getattr(r, dk))
        if r.ratio > 1.0 + 1e-9:
            _bad_marker(s, x, yd)
            _x_marker(s, x, Y(getattr(r, ck)))
        else:
            s.circle(x, yd, 2.0, C_REQ)
            s.circle(x, Y(getattr(r, ck)), 1.6, C_PROV)
    _frame(s, left, top, pw, h)

    _x_labels(s, X, xs, xticks, y0, x_min, x_max)
    s.text(left + pw / 2, y0 + 36, "Station", "middle", 10, INK)

    lx, ly = left + 8, 35.0
    dem_lab = {"M": "M_u", "V": "V_u", "T": "T_u"}[kind]
    cap_lab = {"M": "φM_n", "V": "φV_n", "T": "φT_n"}[kind]
    s.line(lx, ly, lx + 18, ly, C_REQ, 1.5)
    s.text(lx + 22, ly + 3, f"{dem_lab} (kombinasi penentu)", "start", 8, C_REQ)
    if kind == "M":
        s.text(left + pw - 4, ly + 3, "M_u+ dan M_u− dicari terpisah", "end", 8, INK)
    s.line(lx + 175, ly, lx + 193, ly, C_PROV, 2.0)
    s.text(lx + 197, ly + 3, cap_lab, "start", 8, C_PROV)
    _bad_marker(s, lx + 250, ly)
    s.text(lx + 258, ly + 3, "gaya > tahanan", "start", 8, C_BAD)
    if kind == "T":
        s.line(lx + 350, ly, lx + 368, ly, C_LIM, 1.4, dash="2 3")
        s.text(lx + 372, ly + 3, "0.25 φT_cr (di bawahnya torsi diabaikan)", "start", 8,
               C_LIM)
    return s.render()


def build_capacity_figures(runs: pd.DataFrame) -> dict[str, str]:
    """Plot M, V, T: gaya terfaktor vs tahanan terfaktor."""
    if runs is None or runs.empty or "phi_M_n" not in runs:
        return {}
    return {k: fig_capacity(runs, k) for k in CAP_KINDS}
