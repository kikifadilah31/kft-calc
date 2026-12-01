"""
Nilai default UI box girder: data penampang dari model (Station 71, Elem 1021,
Part J[1022]) dan 34 tendon (A_ps, y_p dari serat atas, x_p dari centerline,
f_pe per tendon).

Tidak ada kalkulasi rekayasa di sini.
"""

SECTION_INFO = {"station": "71", "elem": "1021", "part": "J[1022]"}
ELEMENT_ID = "STA71-E1021"

# Gaya terfaktor bawaan UI: kombinasi paling berpengaruh di Elem 1021 J[1022]
# dari gaya ultimate model, yaitu E1_STR_Y000PP (penentu envelope batch untuk
# A_s pelat atas/bawah, A_l web, dan A_t; T_u terbesar sehingga torsi aktif).
# Konvensi sama dengan batch: M_u = |Moment-y| (negatif), V_u = |Shear-z|,
# T_u = |Torsion|, N_u = Axial (tarik +), V_p = 0 (prategang sudah di model).
FORCE_COMBO = "E1_STR_Y000PP"
FORCE_DEFAULTS = {
    "M_u": 593765.85,  # kN.m, Moment-y = -593765.85 (momen negatif)
    "V_u": 26083.12,  # kN
    "V_p": 0.0,  # kN
    "T_u": 40127.34,  # kN.m
    "N_u": -3346.15,  # kN (tekan)
}

# f_cpe (MPa) dari tegangan beban PR di Elem 1021 J[1022]: rata-rata
# Sig-xx(Summation) Pos-1/Pos-2 (serat atas = serat tarik momen negatif)
# = -13 500 kN/m2 -> 13.5 MPa tekan.
FCPE_DEFAULT = 13.5

SECTION_DEFAULTS = {
    "h": 6000.0,
    "b_top": 11200.0,
    "t_top": 495.330957,
    "b_bot": 6300.0,
    "t_bot": 900.0,
    "t_web": 800.0,  # bw = 1600 untuk 2 web
    "A_g_override": 18579454.55,
    "I_g_override": 9.22424e13,  # Ix model; y_t = Ix / Sc_top
    "S_top_override": 30033922990.0,
    "S_bot_override": 29557428825.0,
    "A_o_override": 28972908.93,
    "p_h_override": 21535.7962,
    "b_e_override": 568.1818182,
}

# (ID, y_p dari serat atas, x_p dari centerline, f_pe) — A_ps = 3080 mm2
_TENDONS = [
    ("B1_P01_T01_L_SGPT", 250, -2750, 1054.082222),
    ("B1_P01_T02_L_SGPT", 750, -2750, 1051.097405),
    ("B1_P01_T03_L_SG01", 150, -3350, 1114.125511),
    ("B1_P01_T04_L_SG02", 150, -2150, 1146.684494),
    ("B1_P01_T05_L_SG03", 150, -3600, 1143.980779),
    ("B1_P01_T06_L_SG04", 150, -1900, 1157.768077),
    ("B1_P01_T07_L_SG05", 150, -3800, 1156.54229),
    ("B1_P01_T08_L_SG06", 150, -1700, 1163.271662),
    ("B1_P01_T09_L_SG07", 150, -4000, 1153.672371),
    ("B1_P01_T10_L_SG07", 150, -1500, 1153.823133),
    ("B1_P01_T11_L_SG08", 150, -4200, 1130.621022),
    ("B1_P01_T12_L_SG09", 150, -1300, 1130.809877),
    ("B1_P01_T13_L_SG09", 150, -4400, 1046.056208),
    ("B1_P01_T14_L_SG10", 150, -1100, 1042.531942),
    ("B1_P01_T15_L_SG11", 356, -3600, 1169.530566),
    ("B1_P01_T16_L_SG12", 409, -1900, 1174.429923),
    ("B1_P01_T17_L_SG13", 357, -3800, 1128.63882),
    ("B1_P01_T01_R_SGPT", 250, 2750, 1052.683499),
    ("B1_P01_T02_R_SGPT", 750, 2750, 1049.698674),
    ("B1_P01_T03_R_SG01", 150, 3350, 1112.235193),
    ("B1_P01_T04_R_SG02", 150, 2150, 1145.407979),
    ("B1_P01_T05_R_SG03", 150, 3600, 1141.799068),
    ("B1_P01_T06_R_SG04", 150, 1900, 1156.621614),
    ("B1_P01_T07_R_SG05", 150, 3800, 1154.321222),
    ("B1_P01_T08_R_SG06", 150, 1700, 1162.330746),
    ("B1_P01_T09_R_SG07", 150, 4000, 1151.434738),
    ("B1_P01_T10_R_SG07", 150, 1500, 1152.984058),
    ("B1_P01_T11_R_SG08", 150, 4200, 1128.491433),
    ("B1_P01_T12_R_SG09", 150, 1300, 1130.174687),
    ("B1_P01_T13_R_SG09", 150, 4400, 1043.906253),
    ("B1_P01_T14_R_SG10", 150, 1100, 1042.071765),
    ("B1_P01_T15_R_SG11", 356, 3600, 1168.418174),
    ("B1_P01_T16_R_SG12", 409, 1900, 1174.092133),
    ("B1_P01_T17_R_SG13", 357, 3800, 1128.531565),
]


def _tendon_text() -> str:
    """Data tendon format "Aps/yp/xp/fpe <ID> <nilai>"."""
    lines = []
    for tid, y, x, fpe in _TENDONS:
        lines += [f"Aps {tid}\t3080", f"yp {tid}\t{y}", f"xp {tid}\t{x}",
                  f"fpe {tid}\t{fpe}"]
    return "\n".join(lines)


DEFAULT_TENDON_TEXT = _tendon_text()
