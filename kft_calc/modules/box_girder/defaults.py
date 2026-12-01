"""
Nilai default UI box girder: penampang dan tendon SINTETIS (bukan data proyek),
dipakai sebagai contoh isian dan kasus uji.

Penampang: box satu sel tinggi 4 m di dekat pilar (momen negatif), 24 tendon
(12 per web) di dekat serat atas. Properti penampang override diisi sama dengan
hasil hitungan geometri, sebagai contoh isian nilai dari model.

Tidak ada kalkulasi rekayasa di sini.
"""

SECTION_INFO = {"station": "50", "elem": "20", "part": "J[21]"}
ELEMENT_ID = "CONTOH-PILAR"

# Gaya terfaktor bawaan UI: dipilih agar semua tulangan dibutuhkan (A_s lentur,
# sengkang di atas minimum, torsi aktif T_u > 0.25 phi T_cr) untuk pengecekan.
FORCE_DEFAULTS = {
    "M_u": 480000.0,  # kN.m
    "V_u": 12000.0,  # kN
    "V_p": 1000.0,  # kN
    "T_u": 20000.0,  # kN.m
    "N_u": 0.0,  # kN
}

SECTION_DEFAULTS = {
    "h": 4000.0,
    "b_top": 12000.0,
    "t_top": 300.0,
    "b_bot": 7000.0,
    "t_bot": 500.0,
    "t_web": 500.0,  # bw = 1000 untuk 2 web
    "A_g_override": 10300000.0,
    "I_g_override": 2.583136e13,  # y_t = I_g / S_top
    "S_top_override": 1.3474888e10,
    "S_bot_override": 1.2401037e10,
    "A_o_override": 23400000.0,
    "p_h_override": 20200.0,
    "b_e_override": 250.0,
}

A_PS_TENDON = 3080  # mm2 per tendon (22 strand 15.2 mm)


def _tendons() -> list[tuple[str, float, float, float]]:
    """(ID, y_p dari serat atas, x_p dari centerline, f_pe) — 12 tendon per web."""
    out = []
    for side, sign in (("L", -1), ("R", 1)):
        for i in range(12):
            y = 200.0 if i < 8 else 450.0
            x = sign * (2600 + 150 * (i % 8) - 600 * (i >= 8))
            out.append((f"T{i + 1:02d}{side}", y, float(x), 1100.0 + 10 * (i % 5)))
    return out


_TENDONS = _tendons()


def _tendon_text() -> str:
    """Data tendon format "Aps/yp/xp/fpe <ID> <nilai>"."""
    lines = []
    for tid, y, x, fpe in _TENDONS:
        lines += [f"Aps {tid}\t{A_PS_TENDON}", f"yp {tid}\t{y:g}", f"xp {tid}\t{x:g}",
                  f"fpe {tid}\t{fpe:g}"]
    return "\n".join(lines)


DEFAULT_TENDON_TEXT = _tendon_text()
