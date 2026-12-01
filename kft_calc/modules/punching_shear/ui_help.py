"""
Teks bantuan (ikon ?) untuk input UI punching shear pilecap.

Hanya keterangan; definisi mengikuti core.py dan gambar acuan Punching.jpg.
"""

from kft_calc.shared.ui_help import REPORT_HELP

HELP: dict[str, str] = {
    "P_u": "Beban aksial terfaktor pada satu tiang (reaksi tiang, kN) yang "
           "menekan pilecap. Status OK bila V_r >= P_u.",
    "fc": "Kuat tekan beton pilecap f'c (MPa), dipakai pada sqrt(f'c) di "
          "Pers. 5.12.8.6.3-1.",
    "D": "Diameter tiang bundar (mm). Luas A = pi D^2/4; tiang diganti persegi "
         "ekuivalen c_1 = c_2 = sqrt(A) (persegi merah di gambar).",
    "t": "Tebal total pilecap (mm).",
    "cover": "Selimut beton (mm). Program memakai d_v = t - cover.",
    "a_1": "Arah 1: jarak dari tepi pilecap ke muka persegi ekuivalen tiang (mm), "
           "yaitu jarak pusat tiang ke tepi dikurangi c_1/2. Dipakai untuk "
           "tiang sudut dan tepi.",
    "a_2": "Arah 2: jarak dari tepi pilecap ke muka persegi ekuivalen tiang (mm). "
           "Dipakai hanya untuk tiang sudut.",
    "position": "Sudut: dua tepi bebas, b_o = a_1 + c_1 + d_v + a_2 + c_2. Tepi: "
                "satu tepi bebas, b_o = 2 a_1 + 2 c_1 + 2 d_v + c_2. Dalam: "
                "keliling penuh, b_o = 2(c_1 + d_v) + 2(c_2 + d_v). Penampang "
                "kritis d_v/2 dari muka persegi ekuivalen.",
    "use_bo_override": "Isi b_o sendiri untuk kasus khusus, mis. penampang "
                       "kritis tiang berdekatan saling tumpang tindih.",
    "bo_override": "Panjang penampang kritis b_o (mm), menimpa hitungan otomatis.",
    **REPORT_HELP,
}
