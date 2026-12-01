"""
Teks bantuan (ikon ?) untuk input UI confinement pier bundar.

Hanya keterangan; definisi mengikuti core.py dan confinement.typ.
"""

from kft_calc.shared.ui_help import REPORT_HELP

HELP: dict[str, str] = {
    "fc": "Kuat tekan beton f'c (MPa), dipakai pada rasio volumetrik spiral "
          "(Pers. 5.11.4.1.4-1 dan 5.6.4.6-1).",
    "fyh": "Tegangan leleh tulangan spiral/transversal f_yh (MPa).",
    "D": "Diameter luar kolom/pier bundar (mm). Batas spasi s_max = D/4 "
         "(5.11.4.1.5).",
    "cover": "Selimut beton dari muka kolom ke sisi luar spiral (mm). Diameter "
             "inti d_c = D - 2 cover.",
    "d_sp": "Diameter batang spiral (mm), menentukan luas satu batang A_sp.",
    **REPORT_HELP,
}
