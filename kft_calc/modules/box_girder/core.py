"""
Logika matematis murni untuk kapasitas penampang box girder beton prategang
pasca-tarik pada Kondisi Batas Kekuatan (Strength Limit States).

Referensi:
    - AASHTO LRFD Bridge Design Specifications, 9th Edition (2020)
    - Pasal 5.5.4.2, 5.6.2, 5.6.3 (lentur), 5.7.2, 5.7.3 (geser & torsi),
      5.12.5.3.8 (prosedur alternatif segmental)
    - Huang & Hu (2020), Concrete Segmental Bridges, Ps. 3.6.2.1
      (kompatibilitas regangan)

Dokumen verifikasi:
    references/reference_for_box_girder/main.typ
    (Panduan Kapasitas Box Girder, satuan SI, terverifikasi oleh User)

Batasan v1:
    - Box satu sel (n_webs = 2), web vertikal, tinggi konstan.
    - Tendon terlekat saja (issue #1); multi-sel menyusul (issue #2).
    - Sengkang web 2 kaki per web.

Konvensi satuan: N, mm, MPa untuk perhitungan; gaya input/output dalam kN
dan kN.m.

LARANGAN:
    - Tidak ada I/O (print, file read/write) di dalam fungsi perhitungan.
    - Semua parameter material dinamis dari User.
"""

import logging
import math
import warnings
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)

# Konstanta peraturan (bukan mutu material)
EPS_CU = 0.003  # Regangan batas beton, 5.6.2.1
EPS_CL = 0.002  # Batas regangan kontrol-tekan, 5.6.2.1
EPS_TL = 0.005  # Batas regangan kontrol-tarik, 5.6.2.1
PHI_MIN_FLEXURE = 0.75  # Batas bawah phi lentur (kontrol-tekan), 5.5.4.2-1
PHI_MAX_RC = 0.90  # Batas atas phi lentur tanpa prategang, 5.5.4.2-2
GAMMA3_RC = 0.67  # 5.6.3.3: AASHTO M 31 (A615) Grade 60, penampang tanpa tendon
N_OUTER = 2  # Kaki luar per web yang memikul A_t torsi (dua muka web)
FPU_PCI_CURVE = 1860.0  # Kurva strand PCI hanya berlaku untuk f_pu = 1860 MPa
SC_TOLERANCE = 1.0e-4  # Toleransi |C/T - 1| metode bagi-dua
SC_MAX_ITER = 80
S_MAX_TORSION = 300.0  # Batas spasi sengkang torsi (mm), konservatif
BAR_DIAMETERS = (13.0, 16.0, 19.0, 22.0, 25.0, 29.0, 32.0)  # Diameter resume (mm)
MAX_BAR_ITER = 6  # Iterasi desain sengkang (mode spasi/diameter)
S_ROUND = 50.0  # Pembulatan spasi hasil (mode input diameter), ke bawah (mm)
S_MAX_LONG = 450.0  # Spasi maksimum tulangan longitudinal (5.10.3.2, 5.12.5.3.8d)


# ─── ENUMS ──────────────────────────────────────────────────────────────────


class MomentSign(str, Enum):
    """Tanda momen lentur pada penampang tinjau."""

    POSITIVE = "positive"  # Sayap atas tertekan (lapangan)
    NEGATIVE = "negative"  # Pelat bawah tertekan (pilar)


class SegmentType(str, Enum):
    """Jenis konstruksi box girder."""

    NON_SEGMENTAL = "non_segmental"
    SEGMENTAL_CIP = "segmental_cip"
    SEGMENTAL_PRECAST = "segmental_precast"


class AsMode(str, Enum):
    """Cara menentukan tulangan non-prategang sisi tarik A_s."""

    GIVEN = "given"  # A_s diinput user
    DESIGN = "design"  # A_s dicari (iterasi) sampai lentur & tulangan minimum OK


class BarMode(str, Enum):
    """Mode penentuan tulangan (semua kelompok: pelat, web, sengkang, A_t)."""

    CHECK = "check"  # Input D dan s, diperiksa
    SPACING = "spacing"  # Input s, output D terkecil (D13-D32)
    DIAMETER = "diameter"  # Input D, output s (dibulatkan ke bawah 50 mm)


class ShearProcedure(str, Enum):
    """Prosedur perhitungan geser dan torsi."""

    GENERAL = "general"  # Pasal 5.7.3 (model penampang)
    SEGMENTAL = "segmental"  # Pasal 5.12.5.3.8 (prosedur alternatif)


# ─── INPUT MODEL ────────────────────────────────────────────────────────────


class TendonLayer(BaseModel):
    """Satu tendon: luas A_ps, jarak y_p dari serat ATAS, dan x_p dari as box.

    x_p (opsional) hanya untuk gambar: negatif = kiri, positif = kanan.
    f_pe (opsional) tegangan efektif tendon; None = memakai f_pe global.
    """

    id: str = ""
    A_ps: float = Field(..., gt=0, description="Luas baja prategang tendon (mm2)")
    y_p: float = Field(..., gt=0, description="Jarak tendon dari serat atas (mm)")
    x_p: float | None = Field(
        default=None, description="Jarak horizontal dari centerline box (mm)"
    )
    f_pe: float | None = Field(
        default=None, gt=0,
        description="Tegangan efektif tendon (MPa); None = f_pe global",
    )


def _is_num(s: str) -> bool:
    try:
        float(s)
    except ValueError:
        return False
    return True


def parse_tendon_text(text: str) -> list[TendonLayer]:
    """Parse data tendon.

    Format baris (pemisah tab/spasi/koma/titik koma):
      - "Aps <ID> <nilai>", "dp|yp <ID> <nilai>" (jarak dari serat atas),
        opsional "xp <ID> <nilai>" (dari centerline box) dan "fpe <ID> <nilai>",
        dipasangkan menurut ID;
      - atau "<ID> <A_ps> <y_p> [<x_p> [<f_pe>]]" (CSV/tabel, judul diabaikan).
    """
    import re

    area: dict[str, float] = {}
    depth: dict[str, float] = {}
    horiz: dict[str, float] = {}
    stress: dict[str, float] = {}
    order: list[str] = []
    rows: list[TendonLayer] = []
    keys = {"aps": area, "a_ps": area, "dp": depth, "d_p": depth, "yp": depth,
            "y_p": depth, "xp": horiz, "x_p": horiz, "fpe": stress, "f_pe": stress}
    for raw in text.splitlines():
        parts = [x for x in re.split(r"[\t,;]+|\s+", raw.strip()) if x]
        if not parts:
            continue
        key = parts[0].lower()
        if key in keys and len(parts) >= 3 and _is_num(parts[-1]):
            tid, val = " ".join(parts[1:-1]), float(parts[-1])
            if tid not in order:
                order.append(tid)
            keys[key][tid] = val
            continue
        if len(parts) >= 3 and _is_num(parts[-1]) and _is_num(parts[-2]):
            n_num = 2
            while n_num < 4 and len(parts) > n_num + 1 and _is_num(parts[-n_num - 1]):
                n_num += 1
            nums = [float(x) for x in parts[-n_num:]]
            rows.append(TendonLayer(
                id=" ".join(parts[:-n_num]), A_ps=nums[0], y_p=nums[1],
                x_p=nums[2] if n_num >= 3 else None,
                f_pe=nums[3] if n_num == 4 else None,
            ))
    for tid in order:
        if tid not in area or tid not in depth:
            raise ValueError(f"Data tendon {tid} tidak lengkap (perlu Aps dan yp).")
        rows.append(TendonLayer(id=tid, A_ps=area[tid], y_p=depth[tid],
                                x_p=horiz.get(tid), f_pe=stress.get(tid)))
    return rows


class BoxGirderInput(BaseModel):
    """Model input kapasitas penampang box girder satu sel.

    Jarak tendon `y_ps` diukur dari serat TARIK; jarak tulangan `d_s` diukur
    dari serat TEKAN. Untuk momen positif serat tarik = bawah, untuk momen
    negatif serat tarik = atas. Bila `tendons` diisi (multi-layer), setiap
    tendon memakai `y_p` dari serat ATAS dan menggantikan `n_strands`/`y_ps`.
    """

    # Material
    fc: float = Field(..., gt=0, le=103, description="Kuat tekan beton f'c (MPa)")
    lam: float = Field(
        default=1.0, gt=0, le=1.0, description="Faktor beton ringan lambda"
    )
    wc: float = Field(
        default=2400.0, gt=1000, le=2600, description="Berat isi beton (kg/m3)"
    )
    K1: float = Field(
        default=1.0, gt=0, description="Faktor koreksi agregat untuk E_c"
    )
    fpu: float = Field(default=1860.0, gt=0, description="Kuat tarik strand (MPa)")
    fpy_ratio: float = Field(
        default=0.90, gt=0, lt=1, description="Rasio f_py / f_pu"
    )
    fpe: float = Field(
        ..., gt=0, description="Tegangan efektif strand setelah kehilangan (MPa)"
    )
    Ep: float = Field(default=197000.0, gt=0, description="Modulus strand (MPa)")
    Es: float = Field(default=200000.0, gt=0, description="Modulus tulangan (MPa)")
    fy: float = Field(
        ..., gt=0, le=420, description="Kuat leleh tulangan & sengkang (MPa)"
    )

    # Geometri
    h: float = Field(..., gt=0, description="Tinggi total box (mm)")
    b_top: float = Field(..., gt=0, description="Lebar efektif pelat atas (mm)")
    t_top: float = Field(..., gt=0, description="Tebal pelat atas (mm)")
    t_web: float = Field(..., gt=0, description="Tebal satu web (mm)")
    n_webs: int = Field(default=2, ge=2, description="Jumlah web (v1: 2)")
    b_bot: float = Field(..., gt=0, description="Lebar pelat bawah sisi luar (mm)")
    b_cant: float | None = Field(
        default=None, ge=0,
        description="Panjang kantilever tiap sisi (mm); None = web vertikal",
    )
    t_bot: float = Field(
        ..., gt=0, description="Tebal pelat bawah di penampang tinjau (mm)"
    )
    d_duct: float = Field(
        default=0.0, ge=0, description="Diameter duct di web (mm)"
    )
    duct_grouted: bool = Field(default=True, description="Duct grouted")

    # Tendon & tulangan pasif sisi tarik
    n_strands: int | None = Field(
        default=None, gt=0, description="Jumlah strand sisi tarik"
    )
    A_strand: float = Field(default=140.0, gt=0, description="Luas 1 strand (mm2)")
    y_ps: float | None = Field(
        default=None, gt=0, description="Titik berat tendon dari serat tarik (mm)"
    )
    tendons: list[TendonLayer] | None = Field(
        default=None,
        description="Tendon multi-layer (A_ps, y_p dari serat atas); menggantikan "
                    "n_strands/y_ps",
    )
    A_s: float = Field(
        default=0.0, ge=0, description="Tulangan non-prategang sisi tarik (mm2)"
    )
    d_s: float = Field(
        ..., gt=0, description="Serat tekan ke titik berat A_s (mm)"
    )

    # Sengkang web (2 kaki per web)
    d_stirrup: float = Field(..., gt=0, description="Diameter sengkang (mm)")
    s: float = Field(..., gt=0, description="Spasi sengkang (mm)")
    n_legs: int = Field(
        default=2, ge=2, le=12,
        description="Jumlah kaki sengkang per web (kaki dalam hanya menahan geser)",
    )
    n_legs_max: int = Field(
        default=6, ge=2, le=12,
        description="Batas kaki per web saat desain otomatis (mode spasi/diameter)",
    )

    # Gaya dalam terfaktor bersamaan (seluruh box)
    M_u: float = Field(..., ge=0, description="Momen terfaktor absolut (kN.m)")
    V_u: float = Field(..., ge=0, description="Geser terfaktor (kN)")
    V_p: float = Field(
        default=0.0, ge=0, description="Komponen vertikal prategang (kN)"
    )
    T_u: float = Field(default=0.0, ge=0, description="Torsi terfaktor (kN.m)")
    N_u: float = Field(
        default=0.0, description="Gaya aksial terfaktor, tarik positif (kN)"
    )

    # Opsi
    moment_sign: MomentSign = Field(default=MomentSign.POSITIVE)
    segment_type: SegmentType = Field(default=SegmentType.NON_SEGMENTAL)
    shear_procedure: ShearProcedure = Field(default=ShearProcedure.GENERAL)

    # Tulangan lentur dan resume tulangan
    As_mode: AsMode = Field(default=AsMode.GIVEN)
    s_slab_bar: float = Field(
        default=150.0, gt=0, description="Spasi tulangan longitudinal pelat (mm)"
    )
    s_web_bar: float = Field(
        default=200.0, gt=0, le=450,
        description="Spasi tulangan longitudinal web A_l (mm), <= 450 (5.7.3.6.3)",
    )
    bar_mode: BarMode = Field(
        default=BarMode.CHECK,
        description="Mode tulangan: check (D & s input), spacing (s -> D), "
                    "diameter (D -> s)",
    )
    D_slab_bar: float = Field(
        default=19.0, gt=0, description="Diameter tulangan longitudinal pelat (mm)"
    )
    D_web_bar: float = Field(
        default=16.0, gt=0, description="Diameter tulangan longitudinal web A_l (mm)"
    )
    s_at: float = Field(
        default=150.0, gt=0,
        description="Spasi tulangan transversal torsi A_t pelat atas/bawah (mm)",
    )
    D_at: float = Field(
        default=16.0, gt=0,
        description="Diameter tulangan transversal torsi A_t pelat (mm)",
    )
    allow_low_fpe: bool = Field(
        default=False,
        description="Izinkan f_pe tendon < 0.5 f_pu (di luar batas 5.6.3.1.1; "
                    "hanya untuk batch dengan peringatan)",
    )
    cover: float = Field(
        default=50.0, gt=0,
        description="Selimut beton ke tepi sengkang (mm), hanya untuk sketsa "
                    "penulangan",
    )

    # Faktor tahanan (5.5.4.2)
    phi_flexure_max: float = Field(
        default=1.0, gt=0, le=1.0,
        description="Batas atas phi lentur pada Pers. 5.5.4.2-1",
    )
    phi_v: float = Field(
        default=0.90, gt=0, le=1.0, description="Faktor tahanan geser & torsi"
    )
    phi_c: float = Field(
        default=0.75, gt=0, le=1.0,
        description="Faktor tahanan aksial (suku N_u pada 5.7.3.5-1)",
    )

    # Input manual properti penampang bruto (None = dari geometri persegi tersusun)
    A_g_override: float | None = Field(
        default=None, gt=0, description="A_g manual (mm2)"
    )
    I_g_override: float | None = Field(
        default=None, gt=0, description="I_g manual (mm4)"
    )
    y_t_override: float | None = Field(
        default=None, gt=0, description="y_t manual, sumbu berat ke serat atas (mm)"
    )
    # Modulus penampang dari model: y_t = h S_bot/(S_top + S_bot), I_g = S_top y_t
    S_top_override: float | None = Field(
        default=None, gt=0, description="Modulus penampang serat atas Sc_top (mm3)"
    )
    S_bot_override: float | None = Field(
        default=None, gt=0, description="Modulus penampang serat bawah Sc_bottom (mm3)"
    )
    # Input manual f_cpe dari model (None = P_e/A_g + P_e e y/I_g)
    f_cpe_override: float | None = Field(
        default=None, ge=0,
        description="f_cpe manual, tegangan tekan prategang efektif di serat tarik "
                    "(MPa)",
    )

    # Input manual geometri torsi (None = dihitung dari geometri)
    A_o_override: float | None = Field(
        default=None, gt=0, description="A_o manual (mm2)"
    )
    p_h_override: float | None = Field(
        default=None, gt=0, description="p_h manual (mm)"
    )
    A_cp_override: float | None = Field(
        default=None, gt=0, description="A_cp manual (mm2)"
    )
    p_c_override: float | None = Field(
        default=None, gt=0, description="p_c manual (mm)"
    )
    b_e_override: float | None = Field(
        default=None, gt=0, description="b_e manual (mm)"
    )

    # Proporsi pembagian A_l torsi (None = proporsi panjang sisi sel)
    Al_ratio_top: float | None = Field(default=None, ge=0, le=1)
    Al_ratio_bot: float | None = Field(default=None, ge=0, le=1)
    Al_ratio_web_left: float | None = Field(default=None, ge=0, le=1)
    Al_ratio_web_right: float | None = Field(default=None, ge=0, le=1)
    # Porsi A_s pelat atas (momen negatif) di kantilever; None = proporsi lebar
    As_ratio_cantilever: float | None = Field(default=None, ge=0, le=1)

    @field_validator("fc")
    @classmethod
    def fc_must_be_standard_grade(cls, v: float) -> float:
        """Peringatan jika f'c bukan mutu beton standar."""
        standard_grades = [25, 30, 35, 40, 45, 50, 55, 60, 65, 70]
        if not any(abs(v - g) < 1.0 for g in standard_grades):
            warnings.warn(
                f"Nilai f'c={v} MPa tidak termasuk mutu beton standar. "
                "Pastikan nilai ini benar.",
                UserWarning,
                stacklevel=2,
            )
        return v

    @model_validator(mode="after")
    def check_consistency(self) -> "BoxGirderInput":
        """Validasi konsistensi geometri, material, dan opsi prosedur."""
        if self.n_webs != 2:
            raise ValueError(
                "v1 hanya mendukung box satu sel (n_webs = 2). "
                "Box multi-sel: lihat issue #2."
            )
        if self.t_top + self.t_bot >= self.h:
            raise ValueError("t_top + t_bot harus lebih kecil dari h.")
        if self.b_top < self.b_bot:
            raise ValueError("b_top harus >= b_bot (flens kantilever).")
        if self.b_cant is not None and 2 * self.b_cant >= self.b_top:
            raise ValueError("2 x b_cant harus lebih kecil dari b_top.")
        geo = box_geometry(self)
        if min(geo["void_w_top"], geo["void_w_bot"]) <= 0:
            raise ValueError(
                "Rongga sel tidak terbentuk: lebar sel terlalu kecil terhadap "
                "lebar horizontal web."
            )
        if self.d_duct >= self.t_web:
            raise ValueError("Diameter duct harus lebih kecil dari t_web.")
        if self.phi_flexure_max < PHI_MIN_FLEXURE:
            raise ValueError(
                f"phi lentur maksimum harus >= {PHI_MIN_FLEXURE} (5.5.4.2-1)."
            )
        if self.y_t_override is not None and self.y_t_override >= self.h:
            raise ValueError("y_t manual harus lebih kecil dari h.")
        if self.tendons is not None:
            # Daftar kosong = penampang tanpa tendon (beton bertulang)
            for td in self.tendons:
                if td.y_p >= self.h:
                    raise ValueError(f"y_p tendon {td.id} harus lebih kecil dari h.")
                lo = 0.0 if self.allow_low_fpe else 0.5 * self.fpu
                if td.f_pe is not None and not (
                    lo <= td.f_pe < self.fpy_ratio * self.fpu
                ):
                    raise ValueError(
                        f"f_pe tendon {td.id} ({td.f_pe:.1f} MPa) harus "
                        "0.5 f_pu <= f_pe < f_py (5.6.3.1.1)."
                    )
                if td.x_p is not None and abs(td.x_p) >= self.b_top / 2:
                    raise ValueError(
                        f"|x_p| tendon {td.id} harus lebih kecil dari b_top/2."
                    )
        else:
            if self.n_strands is None or self.y_ps is None:
                raise ValueError("Isi n_strands dan y_ps, atau daftar tendons.")
            if self.y_ps >= self.h:
                raise ValueError("y_ps harus lebih kecil dari h.")
        if self.S_bot_override is not None and self.S_top_override is None:
            raise ValueError("Sc_bottom memerlukan Sc_top.")
        if (self.S_top_override is not None and self.S_bot_override is None
                and self.I_g_override is None):
            raise ValueError("Sc_top tanpa I_g manual memerlukan Sc_bottom.")
        if self.S_top_override is not None and self.y_t_override is not None:
            raise ValueError("Sc_top tidak boleh bersamaan dengan y_t manual.")
        if (self.S_top_override is not None and self.I_g_override is not None
                and self.I_g_override / self.S_top_override >= self.h):
            raise ValueError("y_t = I_g / Sc_top harus lebih kecil dari h.")
        if self.d_s > self.h:
            raise ValueError("d_s tidak boleh melebihi h.")
        if 2 * self.cover >= min(self.t_top, self.t_bot, self.t_web):
            raise ValueError(
                "2 x selimut harus lebih kecil dari tebal pelat dan web."
            )
        if self.fpe < 0.5 * self.fpu:
            raise ValueError(
                f"f_pe ({self.fpe} MPa) < 0.5 f_pu: metode bonded tendon "
                "5.6.3.1.1 tidak berlaku (wajib kompatibilitas regangan)."
            )
        if self.fpe >= self.fpy_ratio * self.fpu:
            raise ValueError("f_pe harus lebih kecil dari f_py.")
        if self.T_u > 0 and self.fc > 69:
            raise ValueError(
                "Torsi atau geser+torsi mensyaratkan f'c <= 69 MPa (5.7.2.1)."
            )
        if (
            self.shear_procedure == ShearProcedure.SEGMENTAL
            and self.segment_type == SegmentType.NON_SEGMENTAL
        ):
            raise ValueError(
                "Prosedur 5.12.5.3.8 hanya untuk box segmental pasca-tarik."
            )
        ratios = (
            self.Al_ratio_top,
            self.Al_ratio_bot,
            self.Al_ratio_web_left,
            self.Al_ratio_web_right,
        )
        if any(r is not None for r in ratios):
            if any(r is None for r in ratios):
                raise ValueError(
                    "Proporsi A_l manual: keempat porsi (pelat atas, pelat bawah, "
                    "web kiri, web kanan) wajib diisi."
                )
            if abs(sum(ratios) - 1.0) > 1e-3:
                raise ValueError(
                    f"Jumlah proporsi A_l harus 1.0 (sekarang {sum(ratios):.3f})."
                )
        return self


# ─── OUTPUT MODELS ──────────────────────────────────────────────────────────


class MaterialResult(BaseModel):
    alpha1: float
    beta1: float
    k: float
    fpy: float
    fr: float
    Ec: float
    sqrt_fc: float


class SectionResult(BaseModel):
    """Properti penampang bruto dan parameter sisi tekan/tarik."""

    A_g: float
    y_t: float
    y_b: float
    I_g: float
    b_comp: float  # Lebar sayap tekan
    hf: float  # Tebal sayap tekan
    b_w: float  # Jumlah tebal web
    t_tension_slab: float
    A_ps: float
    d_p: float
    d_t: float
    P_e: float  # kN
    e: float  # Eksentrisitas terhadap serat tarik (mm)
    y_tension: float  # Sumbu berat ke serat tarik (mm)
    S_tension: float  # Modulus penampang serat tarik (mm3)
    # Nilai geometri (persegi tersusun) dan flag input manual
    A_g_geo: float
    I_g_geo: float
    y_t_geo: float
    A_g_is_override: bool
    I_g_is_override: bool
    y_t_is_override: bool
    S_is_override: bool = False
    S_top: float | None = None
    S_bot: float | None = None
    # Tendon (resultan dan per tendon)
    y_ps: float = 0.0  # Resultan tendon dari serat tarik (mm)
    y_p_c: float = 0.0  # Resultan tendon dari serat atas (mm)
    tendon_rows: list[dict] = []  # id, A_ps, y_p, x_p, d_p, f_pe, f_pe_global
    f_pe_avg: float = 0.0  # P_e / A_ps (MPa)
    fpe_per_tendon: bool = False  # Ada tendon dengan f_pe sendiri
    y_ps_P: float = 0.0  # Titik berat gaya prategang dari serat tarik (mm)
    multi_tendon: bool = False
    # Geometri web (miring bila b_cant diinput)
    b_cant: float
    b_cell_top: float  # Lebar luar sel di serat atas
    psi_deg: float  # Kemiringan web terhadap vertikal
    t_web_h: float  # Lebar horizontal satu web, t_web / cos psi
    A_outer: float  # Luas poligon luar
    A_void: float  # Luas rongga sel


class FlexureApproxResult(BaseModel):
    """Lentur metode pendekatan (5.6.3.1.1, 5.6.3.2.2)."""

    As_used: float
    c_rect: float
    a_rect: float
    is_rectangular: bool
    c: float
    a: float
    fps: float
    c_over_ds: float | None
    fs_yield_valid: bool
    M_n: float
    eps_t: float
    phi: float
    M_r: float


class MinReinfResult(BaseModel):
    gamma1: float
    gamma2: float
    gamma3: float
    fcpe: float
    fcpe_geo: float  # Nilai hasil P_e/A_g + P_e e y/I_g
    fcpe_is_override: bool
    M_cr: float
    M_min: float  # min(1.33 M_u, M_cr)


class SCLayer(BaseModel):
    name: str
    kind: str  # "p" tendon, "s" tulangan
    A: float
    d: float
    e0: float
    d_eps: float
    eps: float
    f: float
    T: float  # kN


class SCIteration(BaseModel):
    no: int
    c: float
    C: float  # kN
    T: float  # kN
    ratio: float


class StrainCompatResult(BaseModel):
    """Kompatibilitas regangan (5.6.3.2.5, Huang & Hu 3.6.2.1)."""

    eps_pe: float
    eps_de: float
    r2: float
    c: float
    a: float
    A_c: float
    C: float  # kN
    y_C: float
    T: float  # kN
    iterations: list[SCIteration]
    n_iter: int
    layers: list[SCLayer]
    M_n: float
    d_t: float
    eps_t: float
    phi: float
    M_r: float
    stress_block: float  # alpha1 f'c (MPa)
    diff_pct: float  # Selisih M_r terhadap metode pendekatan (%)


class ShearGeneralResult(BaseModel):
    """Geser Prosedur Umum 5.7.3, ditinjau per web."""

    V_u_web: float
    V_p_web: float
    M_u_web: float
    d_e: float
    d_v: float
    d_v_cands: list[float]
    b_v: float
    lambda_duct: float
    V_shear_eps: float  # V_u atau V_eff per web yang dipakai di eps_s
    eps_s_num: float  # Pembilang eps_s (N)
    eps_s_den: float  # Penyebut eps_s (N)
    eps_s_raw: float
    eps_s: float
    theta: float
    beta: float
    cot_theta: float
    V_c: float
    transverse_required: bool
    transverse_limit: float  # 0.5 phi (V_c + V_p)
    Av_s_req: float
    A_bar: float  # Luas satu kaki sengkang (mm2)
    Av_s_prov: float
    V_s: float
    V_n_sum: float  # V_c + V_s + V_p
    V_n: float
    V_n_max: float
    phi_V_n: float
    v_u: float
    s_max: float
    Av_s_min: float
    ratio: float


class ShearSegmentalResult(BaseModel):
    """Geser prosedur segmental 5.12.5.3.8, seluruh box."""

    d: float
    b_v: float
    f_pc: float
    K_raw: float
    K: float
    V_u_star: float
    V_c: float
    transverse_required: bool
    transverse_limit: float
    Av_s_req: float
    A_bar: float
    Av_s_prov: float
    V_s: float
    V_n_sum: float  # V_c + V_s
    V_n_max: float
    V_n: float
    phi_V_n: float
    v_u: float
    s_max: float
    Av_s_min: float
    ratio: float


class TorsionResult(BaseModel):
    """Torsi pada penampang berongga (5.7.2.1, 5.7.3.6, 5.12.5.3.8d)."""

    A_o: float
    p_h: float
    A_cp: float
    p_c: float
    b_e: float
    # Nilai geometri (sebelum override) dan flag input manual
    w_top_cl: float  # Lebar garis sumbu sel di pelat atas (mm)
    w_bot_cl: float  # Lebar garis sumbu sel di pelat bawah (mm)
    h_cl: float  # Tinggi garis sumbu sel (mm)
    l_web_cl: float  # Panjang garis sumbu web (miring) (mm)
    A_o_geo: float
    p_h_geo: float
    A_cp_geo: float
    p_c_geo: float
    b_e_geo: float
    A_o_is_override: bool
    p_h_is_override: bool
    A_cp_is_override: bool
    p_c_is_override: bool
    b_e_is_override: bool
    be_limit: float  # A_cp / p_c
    be_ok: bool
    f_pc: float
    K: float
    T_cr: float
    T_lim: float  # 0.25 phi T_cr
    required: bool
    # Prosedur umum (diisi bila required & general)
    V_eff: float | None = None
    At_s_req: float | None = None
    Av_s_shear: float | None = None
    Av_s_per_leg: float | None = None  # Bagian geser per kaki luar
    leg_req: float | None = None
    leg_prov: float | None = None
    s_max: float | None = None
    V_s_web: float | None = None
    V_n_web: float | None = None
    phi_V_n_web: float | None = None
    # Prosedur segmental
    stress_combo: float | None = None
    stress_limit: float | None = None
    # Tulangan longitudinal torsi
    A_l: float | None = None


class RebarDistribution(BaseModel):
    """Pembagian tulangan longitudinal untuk penulangan (tidak memengaruhi
    kapasitas): A_l torsi per sisi sel dan A_s sisi tarik."""

    tension_slab: str  # "top" (momen negatif) atau "bot" (momen positif)
    # A_l torsi (None bila torsi diabaikan)
    Al_ratios_manual: bool
    ratio_top: float
    ratio_bot: float
    ratio_web_left: float
    ratio_web_right: float
    A_l_top: float | None
    A_l_bot: float | None
    A_l_web_left: float | None
    A_l_web_right: float | None
    # A_s sisi tarik
    As_ratio_manual: bool
    ratio_cantilever: float  # 0 untuk momen positif
    A_s_cantilever: float
    A_s_cell: float
    A_s_tension_total: float  # A_s di sel + porsi A_l pelat sisi tarik


class AsDesignStep(BaseModel):
    no: int
    A_s: float
    M_r: float
    T_dem: float | None = None  # Kebutuhan tarik longitudinal 5.7.3.5-1 (kN)
    T_cap: float | None = None  # A_ps f_ps + A_s f_y (kN)
    ok: bool


class AsDesignResult(BaseModel):
    """Iterasi kebutuhan A_s lentur (mode desain)."""

    target: float  # max(M_u, min(1.33 M_u, M_cr)) (kN.m)
    M_r0: float  # M_r tanpa A_s
    A_s_req: float  # A_s perlu kontinu (mm2), semua syarat
    A_s_req_flex: float  # A_s perlu dari lentur + tulangan minimum saja (mm2)
    check_long: bool  # 5.7.3.5 ikut syarat (prosedur umum)
    governs: str  # "lentur" / "5.7.3.5"
    steps: list[AsDesignStep]
    width: float  # Lebar penempatan tulangan (mm)
    spacing: float
    n_bars: int
    D: float | None
    bundle: int = 1
    A_s_prov: float
    ok: bool
    note: str


class ScheduleRow(BaseModel):
    """Satu baris resume diameter–spasi tulangan."""

    location: str
    length: float  # Lebar/panjang penempatan (mm)
    spacing: float
    faces: int
    A_req: float  # mm2 (sengkang: luas satu kaki)
    D: float | None
    n: int  # Jumlah batang (sengkang: 0)
    A_prov: float
    ratio: float
    status: str
    # Untuk sketsa: top_cant, top_cell, bot, web_left, web_right, stirrup,
    # at_top, at_bot (tulangan transversal torsi A_t di pelat atas/bawah sel);
    # face: outer (serat terluar, perimeter luar sengkang) atau inner
    zone: str = ""
    face: str = "outer"
    bundle: int = 1  # Batang per bundle (2 = dua batang disatukan)


class TransverseDesign(BaseModel):
    """Pemilihan tulangan transversal (sengkang web atau A_t pelat)."""

    mode: str
    q: float  # Kebutuhan luas per batang per spasi (mm2/mm)
    s_max: float  # Spasi maksimum (mm)
    D: float
    s: float
    A_bar: float
    ratio: float  # q s / A_bar
    ok: bool
    status: str
    q_shear: float = 0.0  # Komponen geser(+torsi) per kaki
    q_min: float = 0.0  # Komponen tulangan transversal minimum per kaki
    n_legs: int = 2  # Jumlah kaki per web (sengkang)
    vn_exceeded: bool = False  # V_u/phi > V_n,maks (perbesar penampang)
    vn_demand: float = 0.0  # V_u/phi (umum per web; segmental V_u*/phi box)
    vn_max: float = 0.0  # V_n,maks


class CapacitySummary(BaseModel):
    """Gaya terfaktor vs tahanan terfaktor seluruh box (untuk plot/batch).

    phi_T_n memakai A_t/s tersedia = kaki sengkang terpasang dikurangi
    kebutuhan geser per kaki (>= 0), dibatasi A_t pelat atas/bawah (tanpa A_t
    pelat -> 0):
    5.7.3.6.2-1 (umum, cot theta, lambda_duct) atau 5.12.5.3.8d-2 (segmental).
    """

    M_u: float  # kN.m (bertanda: negatif = momen negatif)
    phi_M_n: float  # kN.m (bertanda sama dengan M_u)
    V_u: float  # kN, seluruh box
    phi_V_n: float  # kN, seluruh box (umum: n x per web)
    T_u: float  # kN.m
    phi_T_n: float  # kN.m
    T_lim: float  # 0.25 phi T_cr (kN.m)
    At_s_avail: float  # mm2/mm per dinding


class LongitudinalResult(BaseModel):
    """Tulangan longitudinal akibat geser (5.7.3.5-1), seluruh box."""

    V_s_total: float
    phi_f: float
    demand: float  # kN
    capacity: float  # kN
    ratio: float


class CheckItem(BaseModel):
    name: str
    clause: str
    unit: str
    demand: float
    capacity: float
    ratio: float
    status: str


class BoxGirderOutput(BaseModel):
    material: MaterialResult
    section: SectionResult
    flexure: FlexureApproxResult
    min_reinf: MinReinfResult
    strain_compat: StrainCompatResult | None
    strain_compat_note: str | None
    flexure_governing: str  # "approx" | "strain_compat"
    M_r_governing: float
    shear_general: ShearGeneralResult | None
    shear_segmental: ShearSegmentalResult | None
    torsion: TorsionResult
    rebar: RebarDistribution
    longitudinal: LongitudinalResult | None
    as_design: AsDesignResult | None = None
    stirrup_design: TransverseDesign | None = None
    at_design: TransverseDesign | None = None
    capacity: CapacitySummary | None = None
    schedule: list[ScheduleRow] = []
    checks: list[CheckItem]
    status: str


# ─── HELPER ─────────────────────────────────────────────────────────────────


def _r(x: float, d: int) -> float:
    """Pembulatan untuk output (perhitungan internal tidak dibulatkan)."""
    return round(x, d)


def _phi_flexure(eps_t: float, phi_max: float, prestressed: bool = True) -> float:
    """Faktor tahanan lentur (5.5.4.2): prategang Pers. 5.5.4.2-1 (<= 1.0),
    tanpa prategang Pers. 5.5.4.2-2 (<= 0.90); dibatasi phi_max input."""
    if prestressed:
        phi = PHI_MIN_FLEXURE + 0.25 * (eps_t - EPS_CL) / (EPS_TL - EPS_CL)
    else:
        phi = min(PHI_MAX_RC, PHI_MIN_FLEXURE
                  + 0.15 * (eps_t - EPS_CL) / (EPS_TL - EPS_CL))
    return min(phi_max, max(PHI_MIN_FLEXURE, phi))


def _strand_stress(eps: float) -> float:
    """Kurva tegangan-regangan strand 1860 MPa (pendekatan PCI, SI)."""
    if eps <= 0.0086:
        return 196500.0 * eps
    return 1860.0 - 0.276 / (eps - 0.007)


def _check(
    name: str, clause: str, unit: str, demand: float, capacity: float, d: int
) -> CheckItem:
    ok = capacity >= demand
    if capacity > 0:
        ratio = demand / capacity
    else:
        ratio = 0.0 if demand <= 0 else 999.0  # tanpa kapasitas
    return CheckItem(
        name=name,
        clause=clause,
        unit=unit,
        demand=_r(demand, d),
        capacity=_r(capacity, d),
        ratio=_r(ratio, 3),
        status="OK" if ok else "NOT OK",
    )


# ─── PERHITUNGAN ────────────────────────────────────────────────────────────


def _material(inp: BoxGirderInput) -> dict:
    """Parameter material (5.4.2.4, 5.4.2.6, 5.6.2.2, 5.6.3.1.1-2)."""
    fc = inp.fc
    if fc <= 69:
        alpha1 = 0.85
    else:
        alpha1 = max(0.75, 0.85 - 0.02 * (fc - 69) / 6.9)
    if fc <= 28:
        beta1 = 0.85
    else:
        beta1 = max(0.65, 0.85 - 0.05 * (fc - 28) / 7)
    sqfc = math.sqrt(fc)
    return {
        "alpha1": alpha1,
        "beta1": beta1,
        "k": 2 * (1.04 - inp.fpy_ratio),
        "fpy": inp.fpy_ratio * inp.fpu,
        "fr": 0.63 * inp.lam * sqfc,
        "Ec": 0.0017 * inp.K1 * inp.wc**2 * fc**0.33,
        "sqrt_fc": sqfc,
    }


def box_geometry(inp: BoxGirderInput) -> dict:
    """Geometri box satu sel simetris (x dari tepi kiri pelat atas, y dari serat
    atas ke bawah). Web lurus dari lebar sel atas b_top - 2 b_cant (serat atas)
    ke b_bot (serat bawah); web vertikal bila b_cant = (b_top - b_bot)/2.
    """
    h, tt, tb = inp.h, inp.t_top, inp.t_bot
    b_cant = inp.b_cant if inp.b_cant is not None else (inp.b_top - inp.b_bot) / 2
    x_bot = (inp.b_top - inp.b_bot) / 2
    psi = math.atan((x_bot - b_cant) / h)  # + bila web melebar ke bawah
    t_h = inp.t_web / math.cos(psi)

    def x_left(y: float) -> float:
        """Muka luar web kiri pada kedalaman y."""
        return b_cant + (x_bot - b_cant) * y / h

    def x_right(y: float) -> float:
        return inp.b_top - x_left(y)

    outer = [
        (0.0, 0.0), (inp.b_top, 0.0), (inp.b_top, tt), (x_right(tt), tt),
        (x_right(h), h), (x_left(h), h), (x_left(tt), tt), (0.0, tt),
    ]
    y1, y2 = tt, h - tb
    void = [
        (x_left(y1) + t_h, y1), (x_right(y1) - t_h, y1),
        (x_right(y2) - t_h, y2), (x_left(y2) + t_h, y2),
    ]
    yc1, yc2 = tt / 2, h - tb / 2  # Garis sumbu pelat atas & bawah
    w_top_cl = x_right(yc1) - x_left(yc1) - t_h
    w_bot_cl = x_right(yc2) - x_left(yc2) - t_h
    h_cl = yc2 - yc1
    l_web_cl = math.hypot(h_cl, (w_top_cl - w_bot_cl) / 2)
    perim = sum(
        math.dist(outer[i], outer[(i + 1) % len(outer)]) for i in range(len(outer))
    )
    return {
        "b_cant": b_cant,
        "b_cell_top": inp.b_top - 2 * b_cant,
        "psi": psi,
        "t_h": t_h,
        "x_left": x_left,
        "x_right": x_right,
        "outer": outer,
        "void": void,
        "void_w_top": void[1][0] - void[0][0],
        "void_w_bot": void[2][0] - void[3][0],
        "w_top_cl": w_top_cl,
        "w_bot_cl": w_bot_cl,
        "h_cl": h_cl,
        "l_web_cl": l_web_cl,
        "perimeter": perim,
    }


def _polygon_props(pts: list) -> tuple[float, float, float]:
    """Luas, momen pertama, dan momen inersia terhadap y = 0 (rumus shoelace)."""
    A = S = I0 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        A += cross / 2
        S += cross * (y1 + y2) / 6
        I0 += cross * (y1 * y1 + y1 * y2 + y2 * y2) / 12
    sign = 1.0 if A >= 0 else -1.0
    return sign * A, sign * S, sign * I0


def _section_props(inp: BoxGirderInput) -> dict:
    """Properti penampang bruto dari poligon luar dikurangi rongga sel."""
    geo = box_geometry(inp)
    Ao, So, Io = _polygon_props(geo["outer"])
    Av, Sv, Iv = _polygon_props(geo["void"])
    A = Ao - Av
    yt = (So - Sv) / A
    I_g = (Io - Iv) - A * yt**2
    return {"A": A, "yt": yt, "yb": inp.h - yt, "I": I_g, "A_outer": Ao,
            "A_void": Av, "geo": geo}


def _flexure_approx(inp: BoxGirderInput, m: dict, sec: dict) -> dict:
    """Lentur metode pendekatan, bonded tendon (5.6.3.1.1, 5.6.3.2.2)."""
    a1, b1, k, fc = m["alpha1"], m["beta1"], m["k"], inp.fc
    Aps, dp, fpu, fy = sec["A_ps"], sec["d_p"], inp.fpu, inp.fy
    b, hf, bw = sec["b_comp"], sec["hf"], sec["b_w"]
    As = inp.A_s  # Tulangan pasif sisi tarik selalu diperhitungkan

    # Perilaku persegi (5.6.3.1.1-4)
    c_rect = (Aps * fpu + As * fy) / (a1 * fc * b1 * b + k * Aps * fpu / dp)
    a_rect = b1 * c_rect
    is_rect = a_rect <= hf
    if is_rect:
        c = c_rect
    else:
        # Perilaku bersayap (5.6.3.1.1-3)
        c = (Aps * fpu + As * fy - a1 * fc * (b - bw) * hf) / (
            a1 * fc * b1 * bw + k * Aps * fpu / dp
        )
    c = max(c, 0.0)
    a = b1 * c
    fps = fpu * (1 - k * c / dp)

    # Momen nominal (5.6.3.2.2-1)
    Mn = Aps * fps * (dp - a / 2) + As * fy * (inp.d_s - a / 2)
    if not is_rect:
        Mn += a1 * fc * (b - bw) * hf * (a / 2 - hf / 2)
    Mn /= 1e6

    # c = 0 (tanpa baja tarik sama sekali): M_n = 0, dianggap kontrol-tarik
    eps_t = EPS_CU * (sec["d_t"] - c) / c if c > 0 else EPS_TL
    phi = _phi_flexure(eps_t, inp.phi_flexure_max, prestressed=Aps > 0)

    c_over_ds = c_rect / inp.d_s if As > 0 else None
    fs_valid = c_over_ds is None or c_over_ds <= EPS_CU / (EPS_CU + EPS_CL)
    return {
        "As_used": As,
        "c_rect": c_rect,
        "a_rect": a_rect,
        "is_rectangular": is_rect,
        "c": c,
        "a": a,
        "fps": fps,
        "c_over_ds": c_over_ds,
        "fs_yield_valid": fs_valid,
        "M_n": Mn,
        "eps_t": eps_t,
        "phi": phi,
        "M_r": phi * Mn,
    }


def _min_reinforcement(inp: BoxGirderInput, m: dict, sec: dict) -> dict:
    """Tulangan minimum, M_cr (5.6.3.3-1); monolit: S_c = S_nc."""
    gamma1 = 1.2 if inp.segment_type == SegmentType.SEGMENTAL_PRECAST else 1.6
    gamma2 = 1.1  # Tendon terlekat
    gamma3 = 1.0 if sec["A_ps"] > 0 else GAMMA3_RC  # 1.0 baja prategang
    P = sec["P_e"] * 1e3
    fcpe_geo = P / sec["A_g"] + P * sec["e"] * sec["y_tension"] / sec["I_g"]
    fcpe = inp.f_cpe_override if inp.f_cpe_override is not None else fcpe_geo
    Mcr = gamma3 * (gamma1 * m["fr"] + gamma2 * fcpe) * sec["S_tension"] / 1e6
    return {
        "gamma1": gamma1,
        "gamma2": gamma2,
        "gamma3": gamma3,
        "fcpe": fcpe,
        "fcpe_geo": fcpe_geo,
        "fcpe_is_override": inp.f_cpe_override is not None,
        "M_cr": Mcr,
        "M_min": min(1.33 * inp.M_u, Mcr),
    }


def _sc_force(
    c: float, layers: list[dict], inp: BoxGirderInput, m: dict, sec: dict
) -> dict:
    """Gaya tekan beton dan tarik baja untuk satu tebakan c."""
    a = m["beta1"] * c
    bf, tf, bw = sec["b_comp"], sec["hf"], sec["b_w"]
    if a <= tf:
        Ac = bf * a
        yc = a / 2
    else:
        Ac = bf * tf + bw * (a - tf)
        yc = (bf * tf * tf / 2 + bw * (a - tf) * (tf + (a - tf) / 2)) / Ac
    Cc = m["alpha1"] * inp.fc * Ac
    res = []
    for L in layers:
        de = EPS_CU * (L["d"] - c) / c
        eps = L["e0"] + de
        if L["kind"] == "p":
            # Tegangan per sub-tendon (f_pe berbeda), f lapis = T/A
            Tl = sum(A_i * _strand_stress(e_i + de) for A_i, e_i in L["subs"])
            f = Tl / L["A"]
        else:
            f = max(-inp.fy, min(inp.fy, inp.Es * eps))
        res.append({**L, "d_eps": de, "eps": eps, "f": f, "T": L["A"] * f})
    T = sum(r["T"] for r in res)
    return {"c": c, "a": a, "Ac": Ac, "Cc": Cc, "yc": yc, "T": T, "res": res}


def _strain_compatibility(inp: BoxGirderInput, m: dict, sec: dict) -> dict:
    """Kompatibilitas regangan dengan metode bagi-dua (5.6.3.2.5)."""
    P = sec["P_e"] * 1e3
    r2 = sec["I_g"] / sec["A_g"]
    eps_pe = sec["f_pe_avg"] / inp.Ep
    eps_de = P / (sec["A_g"] * m["Ec"]) * (1 + sec["e"] ** 2 / r2)
    groups = sec["groups"]
    layers = []
    for g in groups:
        # Dekompresi di level lapis: P/(A E_c) (1 + e e_i / r^2); regangan awal
        # tiap sub-tendon = f_pe,i/E_p + eps_de,lapis.
        de_i = P / (sec["A_g"] * m["Ec"]) * (1 + sec["e"] * g["e"] / r2)
        subs = [(A_i, f_i / inp.Ep + de_i) for A_i, f_i in g["subs"]]
        layers.append({
            "name": "Tendon" if len(groups) == 1
            else f"Tendon @ {g['y_p']:.0f} mm ({g['n']}x)",
            "kind": "p",
            "A": g["A"],
            "d": inp.h - g["y_ps"],
            "e0": sum(A_i * e_i for A_i, e_i in subs) / g["A"],
            "subs": subs,
        })
    if inp.A_s > 0:
        layers.append(
            {"name": "Tulangan non-prategang", "kind": "s", "A": inp.A_s, "d": inp.d_s,
             "e0": 0.0}
        )

    lo, hi = 1.0, inp.h
    log: list[dict] = []
    r: dict = {}
    for _ in range(SC_MAX_ITER):
        c = (lo + hi) / 2
        r = _sc_force(c, layers, inp, m, sec)
        log.append({"c": c, "C": r["Cc"], "T": r["T"]})
        if abs(r["Cc"] / r["T"] - 1) <= SC_TOLERANCE:
            break
        if r["Cc"] > r["T"]:
            hi = c
        else:
            lo = c

    Mn = (sum(x["T"] * x["d"] for x in r["res"]) - r["Cc"] * r["yc"]) / 1e6
    dt = max(L["d"] for L in layers)
    eps_t = EPS_CU * (dt - r["c"]) / r["c"]
    phi = _phi_flexure(eps_t, inp.phi_flexure_max, prestressed=sec["A_ps"] > 0)
    return {
        "eps_pe": eps_pe,
        "eps_de": eps_de,
        "r2": r2,
        "force": r,
        "log": log,
        "M_n": Mn,
        "d_t": dt,
        "eps_t": eps_t,
        "phi": phi,
        "M_r": phi * Mn,
    }


def _torsion_geometry(inp: BoxGirderInput, sec: dict, m: dict) -> dict:
    """Dimensi sel tertutup untuk torsi (5.7.2.1, C5.7.2.1)."""
    tt, tb, bw1 = inp.t_top, inp.t_bot, inp.t_web
    cell = sec["geo"]
    w_top, w_bot, h_cl = cell["w_top_cl"], cell["w_bot_cl"], cell["h_cl"]
    Ao = (w_top + w_bot) / 2 * h_cl  # Trapesium garis sumbu sel
    ph = w_top + w_bot + 2 * cell["l_web_cl"]
    Acp = sec["A_outer"]  # Luas poligon luar
    pc = cell["perimeter"]  # Keliling poligon luar

    # b_e: setengah diameter duct (di-grout) atau penuh (tanpa grout) dikurangkan
    # dari web dan pelat sisi tarik yang memuat tendon.
    red = inp.d_duct / 2 if inp.duct_grouted else inp.d_duct
    if inp.moment_sign == MomentSign.POSITIVE:
        t_tens, t_comp = tb, tt
    else:
        t_tens, t_comp = tt, tb
    be = min(t_tens - red, bw1 - red, t_comp)

    # Input manual menggantikan nilai geometri bila diisi
    geo = {"A_o": Ao, "p_h": ph, "A_cp": Acp, "p_c": pc, "b_e": be}
    eff = {}
    for key, val in geo.items():
        override = getattr(inp, f"{key}_override")
        eff[key] = override if override is not None else val
        eff[f"{key}_geo"] = val
        eff[f"{key}_is_override"] = override is not None
    Ao, ph, Acp, pc, be = (eff[k] for k in ("A_o", "p_h", "A_cp", "p_c", "b_e"))

    # f_pc dengan gaya aksial terfaktor (tarik positif)
    fpc = (sec["P_e"] * 1e3 - inp.N_u * 1e3) / sec["A_g"]
    # f_pc tarik (N_u tarik > P_e) memperkecil K; akar dibatasi >= 0
    K = min(2.0, math.sqrt(max(0.0, 1 + fpc / (0.33 * inp.lam * m["sqrt_fc"]))))
    Tcr = 0.33 * K * inp.lam * m["sqrt_fc"] * 2 * Ao * be / 1e6
    Tlim = 0.25 * inp.phi_v * Tcr
    return {
        **eff,
        "t_tens": t_tens,
        "t_comp": t_comp,
        "be_limit": Acp / pc,
        "be_ok": be <= Acp / pc,
        "f_pc": fpc,
        "K": K,
        "T_cr": Tcr,
        "T_lim": Tlim,
        "required": inp.T_u > Tlim,
        "w_top_cl": w_top,
        "w_bot_cl": w_bot,
        "h_cl": h_cl,
        "l_web_cl": cell["l_web_cl"],
    }


def _shear_general(
    inp: BoxGirderInput, m: dict, sec: dict, flex: dict, tor: dict
) -> dict:
    """Geser Prosedur Umum (5.7.3) per web, dengan V_eff bila torsi."""
    nw = inp.n_webs
    sqfc, lam, fy = m["sqrt_fc"], inp.lam, inp.fy
    Vu_w = inp.V_u / nw
    Vp_w = inp.V_p / nw

    # d_e (5.7.2.8-2) dan d_v (5.7.2.8)
    As_f = flex["As_used"]
    Aps, fps, dp = sec["A_ps"], flex["fps"], sec["d_p"]
    T_de = Aps * fps + As_f * fy
    de = (Aps * fps * dp + As_f * fy * inp.d_s) / T_de if T_de > 0 else inp.d_s
    dv_cands = [de - flex["a"] / 2, 0.9 * de, 0.72 * inp.h]
    dv = max(dv_cands)

    # b_v dan lambda_duct (5.7.2.8, 5.7.3.3-5)
    if inp.duct_grouted:
        bv = inp.t_web
        lduct = 1 - 2.0 * (inp.d_duct / inp.t_web) ** 2
    else:
        bv = inp.t_web - inp.d_duct
        lduct = 1.0

    # V_eff (5.7.3.4.2-6) menggantikan V_u pada eps_s bila torsi diperhitungkan
    V_eps = Vu_w
    if tor["required"]:
        V_eps = Vu_w + inp.T_u * 1e3 * inp.d_s / (2 * tor["A_o"])

    # eps_s (5.7.3.4.2-4), per web; A_s sisi tarik selalu diikutkan
    Mu_w = max(inp.M_u / nw, abs(V_eps - Vp_w) * dv / 1e3)
    num = (
        Mu_w * 1e6 / dv
        + 0.5 * inp.N_u * 1e3 / nw
        + abs(V_eps - Vp_w) * 1e3
        - (Aps / nw) * 0.7 * inp.fpu
    )
    den = inp.Es * inp.A_s / nw + inp.Ep * Aps / nw
    es_raw = num / den if den > 0 else 6.0e-3  # tanpa baja tarik: batas atas
    es = min(6.0e-3, max(0.0, es_raw))
    theta = 29 + 3500 * es
    beta = 4.8 / (1 + 750 * es)
    cot = 1 / math.tan(math.radians(theta))

    # V_c (5.7.3.3-3)
    Vc = 0.083 * beta * lam * sqfc * bv * dv / 1e3
    tr_limit = 0.5 * inp.phi_v * (Vc + Vp_w)

    # Tulangan transversal perlu dan tersedia (5.7.3.3-4)
    Vs_req = max(0.0, Vu_w / inp.phi_v - Vc - Vp_w)
    Avs_req = Vs_req * 1e3 / (fy * dv * cot * lduct)
    A_bar = math.pi * inp.d_stirrup**2 / 4
    Avs_prov = inp.n_legs * A_bar / inp.s

    # Torsi: kebutuhan A_t/s mengurangi kapasitas kaki sengkang untuk geser
    At_s = 0.0
    if tor["required"]:
        At_s = inp.T_u * 1e6 / (inp.phi_v * 2 * tor["A_o"] * fy * cot * lduct)
    # V_s tidak negatif: sengkang yang habis untuk torsi tidak menahan geser
    # (A_t hanya di kaki luar; kaki dalam tambahan sepenuhnya untuk geser)
    Vs = max(0.0, (Avs_prov - N_OUTER * At_s) * fy * dv * cot * lduct / 1e3)
    Vn_max = 0.25 * inp.fc * bv * dv / 1e3 + Vp_w
    Vn = min(Vc + Vs + Vp_w, Vn_max)

    # s_max (5.7.2.6) dan A_v,min (5.7.2.5-1)
    vu = abs(Vu_w - inp.phi_v * Vp_w) * 1e3 / (inp.phi_v * bv * dv)
    if vu < 0.125 * inp.fc:
        smax = min(0.8 * dv, 600.0)
    else:
        smax = min(0.4 * dv, 300.0)
    Avmin = 0.083 * lam * sqfc * bv / fy

    return {
        "V_u_web": Vu_w,
        "V_p_web": Vp_w,
        "M_u_web": Mu_w,
        "d_e": de,
        "d_v": dv,
        "d_v_cands": dv_cands,
        "b_v": bv,
        "lambda_duct": lduct,
        "V_shear_eps": V_eps,
        "eps_s_num": num,
        "eps_s_den": den,
        "eps_s_raw": es_raw,
        "eps_s": es,
        "theta": theta,
        "beta": beta,
        "cot_theta": cot,
        "V_c": Vc,
        "transverse_required": Vu_w > tr_limit or tor["required"],
        "transverse_limit": tr_limit,
        "Av_s_req": Avs_req,
        "Av_s_prov": Avs_prov,
        "A_bar": A_bar,
        "At_s": At_s,
        "V_s": Vs,
        "V_n": Vn,
        "V_n_max": Vn_max,
        "phi_V_n": inp.phi_v * Vn,
        "v_u": vu,
        "s_max": smax,
        "Av_s_min": Avmin,
    }


def _shear_segmental(inp: BoxGirderInput, m: dict, sec: dict, tor: dict) -> dict:
    """Geser prosedur alternatif segmental (5.12.5.3.8), seluruh box."""
    sqfc, lam, fy = m["sqrt_fc"], inp.lam, inp.fy
    d = max(0.8 * inp.h, sec["d_p"])
    bv = inp.n_webs * inp.t_web
    fpc = tor["f_pc"]
    K_raw = math.sqrt(max(0.0, 1 + fpc / (0.166 * lam * sqfc)))
    K = min(2.0, K_raw)
    Vu_star = inp.V_u - inp.V_p  # V_p ditambahkan pada beban (5.12.5.3.8b)
    Vc = 0.166 * K * lam * sqfc * bv * d / 1e3
    tr_limit = 0.5 * inp.phi_v * Vc
    Vs_req = max(0.0, Vu_star / inp.phi_v - Vc)
    Avs_req = Vs_req * 1e3 / (fy * d)
    A_bar = math.pi * inp.d_stirrup**2 / 4
    Avs_prov = inp.n_webs * inp.n_legs * A_bar / inp.s
    Vs = Avs_prov * fy * d / 1e3
    Vn_max = 1.0 * lam * sqfc * bv * d / 1e3
    Vn = min(Vc + Vs, Vn_max)
    vu = Vu_star * 1e3 / (inp.phi_v * bv * d)
    if vu < 0.125 * inp.fc:
        smax = min(0.8 * d, 600.0)
    else:
        smax = min(0.4 * d, 300.0)
    Avmin = 0.083 * lam * sqfc * bv / fy
    return {
        "d": d,
        "b_v": bv,
        "f_pc": fpc,
        "K_raw": K_raw,
        "K": K,
        "V_u_star": Vu_star,
        "V_c": Vc,
        "transverse_required": Vu_star > tr_limit or tor["required"],
        "transverse_limit": tr_limit,
        "Av_s_req": Avs_req,
        "Av_s_prov": Avs_prov,
        "A_bar": A_bar,
        "V_s": Vs,
        "V_n_max": Vn_max,
        "V_n": Vn,
        "phi_V_n": inp.phi_v * Vn,
        "v_u": vu,
        "s_max": smax,
        "Av_s_min": Avmin,
    }


def tendon_groups(inp: BoxGirderInput) -> list[dict]:
    """Kelompok tendon per kedalaman: A, y_p (serat atas), y_ps (serat tarik).

    Momen negatif: serat tarik = atas, y_ps = y_p (d_p = h - y_p).
    Momen positif: serat tarik = bawah, y_ps = h - y_p (d_p = y_p).
    Setiap kelompok menyimpan sub-tendon (A_i, f_pe,i) dan gaya F = sum A_i f_pe,i.
    """
    neg = inp.moment_sign == MomentSign.NEGATIVE
    if inp.tendons is None:
        y_top = inp.y_ps if neg else inp.h - inp.y_ps
        A = inp.n_strands * inp.A_strand
        return [{"A": A, "y_p": y_top, "y_ps": inp.y_ps, "n": 1, "ids": ["Tendon"],
                 "subs": [(A, inp.fpe)], "F": A * inp.fpe}]
    out: dict[float, dict] = {}
    for td in inp.tendons:
        g = out.setdefault(round(td.y_p, 6), {
            "A": 0.0, "y_p": td.y_p, "y_ps": td.y_p if neg else inp.h - td.y_p,
            "n": 0, "ids": [], "subs": [], "F": 0.0,
        })
        fpe = td.f_pe if td.f_pe is not None else inp.fpe
        g["A"] += td.A_ps
        g["n"] += 1
        g["ids"].append(td.id)
        g["subs"].append((td.A_ps, fpe))
        g["F"] += td.A_ps * fpe
    return sorted(out.values(), key=lambda g: g["y_ps"])


def _section_dict(inp: BoxGirderInput) -> dict:
    """Properti penampang (dengan input manual) dan data sisi tekan/tarik."""
    p = _section_props(inp)
    geo = dict(p)
    # Input manual properti penampang menggantikan nilai geometri
    if inp.A_g_override is not None:
        p["A"] = inp.A_g_override
    if inp.I_g_override is not None:
        p["I"] = inp.I_g_override
    if inp.y_t_override is not None:
        p["yt"] = inp.y_t_override
        p["yb"] = inp.h - inp.y_t_override
    if inp.S_top_override is not None:
        St = inp.S_top_override
        if inp.I_g_override is not None:
            # I_g dari model, y_t = I_g / Sc_top (Sc_bottom tidak dipakai)
            p["yt"] = inp.I_g_override / St
        else:
            Sb = inp.S_bot_override
            p["yt"] = inp.h * Sb / (St + Sb)
            p["I"] = St * p["yt"]
        p["yb"] = inp.h - p["yt"]

    # ── Sisi tekan/tarik sesuai tanda momen ──
    if inp.moment_sign == MomentSign.POSITIVE:
        b_comp, hf, t_tens = inp.b_top, inp.t_top, inp.t_bot
        y_tens = p["yb"]
    else:
        b_comp, hf, t_tens = inp.b_bot, inp.t_bot, inp.t_top
        y_tens = p["yt"]
    groups = tendon_groups(inp)
    A_ps = sum(g["A"] for g in groups)
    F = sum(g["F"] for g in groups)
    if A_ps > 0:
        y_ps = sum(g["A"] * g["y_ps"] for g in groups) / A_ps
        y_ps_P = sum(g["F"] * g["y_ps"] for g in groups) / F  # titik berat gaya
    else:
        # Tanpa tendon (beton bertulang): d_p = d_t = d_s, tanpa prategang
        y_ps = y_ps_P = inp.h - inp.d_s
    d_p = inp.h - y_ps
    P_e = F / 1e3
    for g in groups:
        g["e"] = y_tens - g["y_ps"]
    sec = {
        "A_g": p["A"],
        "y_t": p["yt"],
        "y_b": p["yb"],
        "I_g": p["I"],
        "b_comp": b_comp,
        "hf": hf,
        "b_w": inp.n_webs * p["geo"]["t_h"],
        "t_tension_slab": t_tens,
        "A_ps": A_ps,
        "d_p": d_p,
        "d_t": d_p,  # Dipakai d_p (konservatif, sesuai panduan)
        "P_e": P_e,
        "e": y_tens - y_ps_P,
        "y_ps": y_ps,
        "y_ps_P": y_ps_P,
        "f_pe_avg": F / A_ps if A_ps > 0 else 0.0,
        "y_p_c": y_ps if inp.moment_sign == MomentSign.NEGATIVE else inp.h - y_ps,
        "groups": groups,
        "S_is_override": inp.S_top_override is not None,
        "y_tension": y_tens,
        "S_tension": p["I"] / y_tens,
        "A_g_geo": geo["A"],
        "I_g_geo": geo["I"],
        "y_t_geo": geo["yt"],
        "A_g_is_override": inp.A_g_override is not None,
        "I_g_is_override": inp.I_g_override is not None,
        "y_t_is_override": inp.y_t_override is not None,
        "geo": p["geo"],
        "A_outer": p["A_outer"],
        "A_void": p["A_void"],
    }
    return sec


def _flexure_block(inp: BoxGirderInput, m: dict, sec: dict) -> tuple:
    """Lentur pendekatan + kompatibilitas regangan; kembalikan M_r governing."""
    flex = _flexure_approx(inp, m, sec)
    sc = None
    sc_note = None
    if sec["A_ps"] <= 0:
        sc_note = ("Kompatibilitas regangan tidak dihitung: penampang tanpa "
                   "tendon (beton bertulang).")
    elif abs(inp.fpu - FPU_PCI_CURVE) < 1e-6:
        sc = _strain_compatibility(inp, m, sec)
    else:
        sc_note = (
            "Kompatibilitas regangan tidak dihitung: kurva strand PCI hanya "
            f"berlaku untuk f_pu = {FPU_PCI_CURVE:.0f} MPa."
        )
    governing = "approx"
    Mr_gov = flex["M_r"]
    if not flex["fs_yield_valid"] and sc is not None:
        governing = "strain_compat"
        Mr_gov = sc["M_r"]
    return flex, sc, sc_note, governing, Mr_gov


def _longitudinal(inp: BoxGirderInput, sec: dict, flex: dict, shg: dict) -> dict:
    """Tulangan longitudinal akibat geser (5.7.3.5-1), seluruh box."""
    Vs_tot = min(inp.n_webs * shg["V_s"], inp.V_u / inp.phi_v)
    dem = (
        inp.M_u * 1e3 / (shg["d_v"] * flex["phi"])
        + 0.5 * inp.N_u / inp.phi_c
        + (abs(inp.V_u / inp.phi_v - inp.V_p) - 0.5 * Vs_tot) * shg["cot_theta"]
    )
    cap = (sec["A_ps"] * flex["fps"] + inp.A_s * inp.fy) / 1e3
    return {"V_s_total": Vs_tot, "phi_f": flex["phi"], "demand": dem, "capacity": cap}


def _bar_area(D: float) -> float:
    return math.pi * D * D / 4


def _pick_bars(A_req: float, length: float, spacing: float,
               faces: int = 1) -> tuple[float | None, int, float, bool]:
    """Diameter terkecil (D13–D32) yang memenuhi A_req pada spasi tertentu.

    Jumlah batang n = faces x (floor(length / spacing) + 1).
    Kembalikan (D, n, A_terpasang, cukup).
    """
    n = faces * (int(length // spacing) + 1)
    if A_req <= 0:
        return None, 0, 0.0, True
    for D in BAR_DIAMETERS:
        if n * _bar_area(D) >= A_req:
            return D, n, n * _bar_area(D), True
    D = BAR_DIAMETERS[-1]
    return D, n, n * _bar_area(D), False


def _floor_s(x: float) -> float:
    return math.floor(x / S_ROUND + 1e-9) * S_ROUND


def _s_min_long(D: float, bundle: int = 1) -> float:
    """Spasi minimum pusat-ke-pusat d + max(1.5 d, 38 mm) (5.10.3.1.2), nilai eksak.

    Bundle: d = diameter ekuivalen luas total, d_eq = sqrt(bundle) D (5.10.3.1.5).
    Spasi input dibandingkan langsung dengan nilai ini; hanya spasi hasil mode
    diameter yang dibulatkan ke kelipatan 50 mm.
    """
    d = math.sqrt(bundle) * D
    return d + max(1.5 * d, 38.0)


def _ceil_s(x: float) -> float:
    return math.ceil(x / S_ROUND - 1e-9) * S_ROUND


BUNDLE_MAX = 2  # Batang per bundle (keputusan User; 5.10.3.1.5 mengizinkan <= 4)


def _select_bars(A_req: float, length: float, faces: int, mode: "BarMode",
                 s_in: float, D_in: float, s_max: float = S_MAX_LONG) -> dict:
    """Pilih tulangan longitudinal sesuai mode; kembalikan D, s, n, bundle,
    A_prov, status. Bila D32 tunggal tidak cukup (mode spasi) atau spasi < minimum
    (mode diameter), dipakai bundle 2 batang (5.10.3.1.5)."""
    mode = BarMode(mode)
    if A_req <= 0:
        return {"D": None, "s": s_in, "n": 0, "bundle": 1, "A_prov": 0.0,
                "ok": True, "status": "tidak perlu"}
    if mode == BarMode.SPACING:
        n = faces * (int(length // s_in) + 1)
        for bundle in range(1, BUNDLE_MAX + 1):
            D = next((d for d in BAR_DIAMETERS
                      if n * bundle * _bar_area(d) >= A_req), None)
            if D is not None:
                break
        fits = D is not None
        if not fits:
            D, bundle = BAR_DIAMETERS[-1], BUNDLE_MAX
        tight = s_in < _s_min_long(D, bundle) - 1e-9
        ok = fits and s_in <= s_max and not tight
        if not fits:
            status = f"{BUNDLE_MAX}D32 tidak cukup"
        elif tight:
            status = "spasi < minimum"
        else:
            status = "OK" if ok else "s > s_max"
        return {"D": D, "s": s_in, "n": n, "bundle": bundle,
                "A_prov": n * bundle * _bar_area(D), "ok": ok, "status": status}
    D = D_in
    bundle = 1
    too_small = False
    if mode == BarMode.DIAMETER:
        for bundle in range(1, BUNDLE_MAX + 1):
            n_face = max(math.ceil(A_req / (faces * bundle * _bar_area(D)) - 1e-9), 2)
            s = min(_floor_s(length / (n_face - 1)), _floor_s(s_max))
            s_min = _s_min_long(D, bundle)
            too_small = s < s_min - 1e-9
            if not too_small:
                break
        s = max(s, _ceil_s(s_min))
        tight = False
    else:  # CHECK
        s = s_in
        tight = s < _s_min_long(D) - 1e-9
    n = faces * (int(length // s) + 1)
    A_prov = n * bundle * _bar_area(D)
    ok = (A_prov >= A_req * (1 - 1e-9) and s <= s_max and not too_small
          and not tight)
    if too_small:
        status = f"{bundle}D{D:.0f} terlalu kecil" if bundle > 1 else "D terlalu kecil"
    elif tight:
        status = "spasi < minimum"
    elif s > s_max:
        status = "s > s_max"
    else:
        status = "OK" if ok else "kurang"
    return {"D": D, "s": s, "n": n, "bundle": bundle, "A_prov": A_prov, "ok": ok,
            "status": status}


def _select_transverse(q: float, mode: "BarMode", s_in: float, D_in: float,
                       s_max: float) -> dict:
    """Pilih tulangan transversal (kebutuhan q mm2/mm per batang) sesuai mode."""
    mode = BarMode(mode)
    if mode == BarMode.SPACING:
        s = s_in
        D = next((d for d in BAR_DIAMETERS if _bar_area(d) >= q * s), None)
        fits = D is not None
        D = D if fits else BAR_DIAMETERS[-1]
        ok = fits and s <= s_max
        status = "OK" if ok else ("D32 tidak cukup" if not fits else "s > s_max")
    elif mode == BarMode.DIAMETER:
        D = D_in
        s = min(_floor_s(_bar_area(D) / q) if q > 0 else _floor_s(s_max),
                _floor_s(s_max))
        ok = s >= S_ROUND
        s = max(s, S_ROUND)
        status = "OK" if ok else "D terlalu kecil"
    else:  # CHECK
        D, s = D_in, s_in
        ok = _bar_area(D) / s >= q * (1 - 1e-9) and s <= s_max
        status = "OK" if ok else ("s > s_max" if s > s_max else "kurang")
    A = _bar_area(D)
    return {"mode": mode.value, "q": q, "s_max": s_max, "D": D, "s": s, "A_bar": A,
            "ratio": q * s / A, "ok": ok, "status": status}


def _tension_slab_width(inp: BoxGirderInput) -> float:
    """Lebar penempatan A_s sisi tarik: pelat atas (negatif) atau bawah."""
    return inp.b_top if inp.moment_sign == MomentSign.NEGATIVE else inp.b_bot


def _design_As(inp: BoxGirderInput) -> dict:
    """Iterasi A_s (biseksi) sampai seluruh syarat sisi tarik terpenuhi.

    Syarat: M_r >= M_u dan M_r >= min(1.33 M_u, M_cr) (5.6.3.3); pada prosedur
    geser umum juga A_ps f_ps + A_s f_y >= kebutuhan 5.7.3.5-1.
    """
    m = _material(inp)
    sec0 = _section_dict(inp)
    mr = _min_reinforcement(inp, m, sec0)
    target = max(inp.M_u, mr["M_min"])
    check_long = inp.shear_procedure == ShearProcedure.GENERAL

    def evaluate(As: float) -> dict:
        trial = inp.model_copy(update={"A_s": As})
        sec = _section_dict(trial)
        blk = _flexure_block(trial, m, sec)
        Mr = blk[4]
        flex_ok = Mr >= target
        dem = cap = None
        if check_long:
            flex = blk[0]
            tor = _torsion_geometry(trial, sec, m)
            shg = _shear_general(trial, m, sec, flex, tor)
            lg = _longitudinal(trial, sec, flex, shg)
            dem, cap = lg["demand"], lg["capacity"]
        ok = flex_ok and (dem is None or cap >= dem)
        return {"A_s": As, "M_r": Mr, "T_dem": dem, "T_cap": cap,
                "ok": ok, "flex_ok": flex_ok}

    A_limit = 0.05 * sec0["A_g"]

    def bisect(key: str, log: list | None) -> tuple[float, bool]:
        """A_s minimum dengan evaluate(A_s)[key] benar; (A_s, dapat dipenuhi)."""
        if evaluate(0.0)[key]:
            return 0.0, True
        hi = 1000.0
        while True:
            e = evaluate(hi)
            if e[key]:
                break
            if log is not None:
                log.append(e)
            hi *= 2
            if hi > A_limit:
                return A_limit, False
        lo = hi / 2 if hi > 1000.0 else 0.0  # hi/2 sudah diketahui gagal
        while hi - lo >= 1.0:
            mid = (lo + hi) / 2
            e = evaluate(mid)
            if log is not None and len(log) < 14:
                log.append(e)
            if e[key]:
                hi = mid
            else:
                lo = mid
        return hi, True

    e0 = evaluate(0.0)
    steps = [e0]
    As_flex, _ = bisect("flex_ok", None)
    width = _tension_slab_width(inp)
    if e0["ok"]:
        As_req, achievable = 0.0, True
        note = "Prategang saja sudah memenuhi; A_s tidak perlu."
    else:
        As_req, achievable = bisect("ok", steps)
        if achievable:
            steps.append(evaluate(As_req))
            note = "A_s perlu dibulatkan ke jumlah batang pada spasi tulangan pelat."
        else:
            note = ("Tidak dapat dipenuhi dengan A_s sampai 5 % A_g; perbesar "
                    "tendon, sengkang, atau penampang.")
    governs = "5.7.3.5" if As_req > As_flex + 1.0 else "lentur"

    def pick(A: float) -> dict:
        return _select_bars(A, width, 1, inp.bar_mode, inp.s_slab_bar,
                            inp.D_slab_bar)

    sel = pick(As_req if achievable else 0.0)
    # Verifikasi setelah pembulatan; naikkan kebutuhan bila syarat belum terpenuhi.
    guard = 0
    while (achievable and sel["ok"] and sel["D"] is not None
           and not evaluate(sel["A_prov"])["ok"]
           and inp.bar_mode != BarMode.CHECK and guard < 50):
        sel = pick(sel["A_prov"] + 1.0)
        guard += 1
    D, n, A_prov, spacing = sel["D"], sel["n"], sel["A_prov"], sel["s"]
    bundle = sel["bundle"]
    ok = achievable
    if achievable and not sel["ok"]:
        ok = False
        note = (f"Tulangan pelat {sel['status']} (mode {inp.bar_mode.value}); "
                "ubah D/spasi atau pakai 2 lapis.")
    return {
        "target": target, "M_r0": e0["M_r"], "A_s_req": As_req,
        "A_s_req_flex": As_flex, "check_long": check_long, "governs": governs,
        "steps": steps, "width": width, "spacing": spacing,
        "n_bars": n if D else 0, "D": D, "bundle": bundle, "A_s_prov": A_prov,
        "ok": ok, "note": note,
    }


def calculate_section_only(inp: BoxGirderInput) -> dict:
    """Properti penampang dan data sisi tekan/tarik (tanpa analisis kapasitas)."""
    return {"sec": _section_dict(inp)}


def calculate_box_girder(inputs: BoxGirderInput) -> BoxGirderOutput:
    """
    Menghitung kapasitas penampang box girder: lentur, geser, dan torsi.

    Pada mode desain (As_mode = design), A_s dicari dengan iterasi lalu
    dibulatkan ke jumlah batang; seluruh perhitungan memakai A_s terpasang.
    """
    def run(inp: BoxGirderInput) -> BoxGirderOutput:
        if inp.As_mode == AsMode.DESIGN:
            design = _design_As(inp)
            return _calculate(inp.model_copy(update={"A_s": design["A_s_prov"]}),
                              design)
        return _calculate(inp, None)

    inp = inputs
    out = run(inp)
    if inp.bar_mode == BarMode.CHECK:
        return out
    # Mode spasi/diameter: sengkang hasil desain dipasang lalu dihitung ulang.
    # Kebutuhan sengkang bergantung lemah pada A_s (theta dari eps_s) dan A_s
    # (5.7.3.5) pada V_s, sehingga diulang sampai pasangan D-s stabil.
    for _ in range(MAX_BAR_ITER):
        st = out.stirrup_design
        if (st.D, st.s, st.n_legs) == (inp.d_stirrup, inp.s, inp.n_legs):
            break
        inp = inp.model_copy(update={"d_stirrup": st.D, "s": st.s,
                                     "n_legs": st.n_legs})
        out = run(inp)
    return out


def _calculate(inputs: BoxGirderInput, design: dict | None) -> BoxGirderOutput:
    """
    Menghitung kapasitas penampang box girder: lentur, geser, dan torsi.

    Referensi:
        AASHTO LRFD Bridge Design Specifications 2020, Pasal 5.5.4.2,
        5.6.2, 5.6.3, 5.7.2, 5.7.3, 5.12.5.3.8.

    Args:
        inputs: Model input tervalidasi.

    Returns:
        Model output berisi hasil antara, daftar pemeriksaan, dan status.
    """
    inp = inputs
    m = _material(inp)
    sec = _section_dict(inp)
    # ── Lentur ──
    flex, sc, sc_note, governing, Mr_gov = _flexure_block(inp, m, sec)
    mr = _min_reinforcement(inp, m, sec)

    # ── Torsi (geometri & syarat), geser ──
    tor = _torsion_geometry(inp, sec, m)
    shg = None
    shs = None
    if inp.shear_procedure == ShearProcedure.GENERAL:
        shg = _shear_general(inp, m, sec, flex, tor)
    else:
        shs = _shear_segmental(inp, m, sec, tor)

    checks: list[CheckItem] = [
        _check("Lentur, M_u <= M_r", "5.6.3.2.1-1", "kN.m", inp.M_u, Mr_gov, 1),
        _check(
            "Tulangan minimum, min(1.33 M_u, M_cr) <= M_r",
            "5.6.3.3-1", "kN.m", mr["M_min"], Mr_gov, 1,
        ),
    ]

    tor_out = {k: tor[k] for k in (
        "A_o", "p_h", "A_cp", "p_c", "b_e", "w_top_cl", "w_bot_cl", "h_cl",
        "l_web_cl",
        "A_o_geo", "p_h_geo", "A_cp_geo", "p_c_geo", "b_e_geo",
        "A_o_is_override", "p_h_is_override", "A_cp_is_override",
        "p_c_is_override", "b_e_is_override",
        "be_limit", "be_ok", "f_pc", "K", "T_cr", "T_lim", "required",
    )}
    longi = None
    fy = inp.fy

    if shg is not None:
        checks += [
            _check("Geser per web, V_u <= phi V_n", "5.7.3.3-1", "kN",
                   shg["V_u_web"], shg["phi_V_n"], 1),
            _check("Spasi sengkang, s <= s_max", "5.7.2.6", "mm",
                   inp.s, shg["s_max"], 0),
            _check("Tulangan transversal minimum", "5.7.2.5-1", "mm2/mm",
                   shg["Av_s_min"], shg["Av_s_prov"], 3),
        ]
        if not tor["required"]:
            checks.append(
                _check("Tulangan transversal perlu (geser)", "5.7.3.3-4",
                       "mm2/mm", shg["Av_s_req"], shg["Av_s_prov"], 3)
            )
        # Tulangan longitudinal (5.7.3.5-1), seluruh box
        longi = _longitudinal(inp, sec, flex, shg)
        checks.append(
            _check("Tulangan longitudinal akibat geser", "5.7.3.5-1", "kN",
                   longi["demand"], longi["capacity"], 0)
        )
        if tor["required"]:
            leg_req = shg["Av_s_req"] / inp.n_legs + shg["At_s"]
            leg_prov = shg["A_bar"] / inp.s
            smax_t = min(shg["s_max"], S_MAX_TORSION)
            Al = (inp.T_u / inp.phi_v) * 1e6 * tor["p_h"] / (2 * tor["A_o"] * fy)
            tor_out.update({
                "V_eff": shg["V_shear_eps"],
                "At_s_req": shg["At_s"],
                "Av_s_shear": shg["Av_s_req"],
                "Av_s_per_leg": shg["Av_s_req"] / inp.n_legs,
                "leg_req": leg_req,
                "leg_prov": leg_prov,
                "s_max": smax_t,
                "V_s_web": shg["V_s"],
                "V_n_web": shg["V_n"],
                "phi_V_n_web": shg["phi_V_n"],
                "A_l": Al,
            })
            checks += [
                _check("Kaki sengkang luar (geser + torsi)", "5.7.3.6.1",
                       "mm2/mm", leg_req, leg_prov, 3),
                _check("Spasi sengkang torsi", "5.7.2.6", "mm",
                       inp.s, smax_t, 0),
            ]
    else:
        assert shs is not None
        checks += [
            _check("Geser seluruh box, V_u* <= phi V_n", "5.12.5.3.8c-1", "kN",
                   shs["V_u_star"], shs["phi_V_n"], 1),
            _check("Spasi sengkang, s <= s_max", "5.7.2.6", "mm",
                   inp.s, shs["s_max"], 0),
            _check("Tulangan transversal minimum", "5.7.2.5-1", "mm2/mm",
                   shs["Av_s_min"], shs["Av_s_prov"], 3),
        ]
        if not tor["required"]:
            checks.append(
                _check("Tulangan transversal perlu (geser)", "5.12.5.3.8c-4",
                       "mm2/mm", shs["Av_s_req"], shs["Av_s_prov"], 3)
            )
        if tor["required"]:
            stress = shs["V_u_star"] * 1e3 / (shs["b_v"] * shs["d"])
            stress += inp.T_u * 1e6 / (2 * tor["A_o"] * tor["b_e"])
            stress_lim = 1.25 * inp.lam * m["sqrt_fc"]
            At_s = inp.T_u * 1e6 / (inp.phi_v * 2 * tor["A_o"] * fy)
            leg_req = shs["Av_s_req"] / (inp.n_legs * inp.n_webs) + At_s
            leg_prov = shs["A_bar"] / inp.s
            smax_t = min(shs["s_max"], S_MAX_TORSION)
            Al = inp.T_u * 1e6 * tor["p_h"] / (2 * inp.phi_v * tor["A_o"] * fy)
            tor_out.update({
                "stress_combo": stress,
                "stress_limit": stress_lim,
                "At_s_req": At_s,
                "Av_s_shear": shs["Av_s_req"],
                "Av_s_per_leg": shs["Av_s_req"] / (inp.n_legs * inp.n_webs),
                "leg_req": leg_req,
                "leg_prov": leg_prov,
                "s_max": smax_t,
                "A_l": Al,
            })
            checks += [
                _check("Batas kombinasi tegangan geser + torsi",
                       "5.12.5.3.8c-6", "MPa", stress, stress_lim, 2),
                _check("Kaki sengkang luar (geser + torsi)", "5.12.5.3.8d-1",
                       "mm2/mm", leg_req, leg_prov, 3),
                _check("Spasi sengkang torsi", "5.7.2.6", "mm",
                       inp.s, smax_t, 0),
            ]

    rebar = _rebar_distribution(inp, tor, tor_out.get("A_l"))
    if shg is not None:
        n_legs_total = inp.n_legs
        Av_s_req = shg["Av_s_req"]
    else:
        n_legs_total = inp.n_legs * inp.n_webs
        Av_s_req = shs["Av_s_req"]
    leg_req = tor_out.get("leg_req")
    if leg_req is None:
        leg_req = Av_s_req / n_legs_total
    sh = shg if shg is not None else shs
    s_max_st = tor_out.get("s_max", sh["s_max"])
    # Batas atas geser (umum 5.7.3.3-2 per web; segmental 5.12.5.3.8c box)
    if shg is not None:
        vn_demand = shg["V_u_web"] / inp.phi_v
    else:
        vn_demand = shs["V_u_star"] / inp.phi_v
    vn_exceeded = vn_demand > sh["V_n_max"] * (1 + 1e-9)
    webs = 1 if shg is not None else inp.n_webs
    At_leg = tor_out.get("At_s_req", 0.0) if tor["required"] else 0.0

    def leg_demand(n: int) -> tuple[float, float, float]:
        """(q, q_geser+torsi, q_min) per kaki luar untuk n kaki per web."""
        q_sh = Av_s_req / (n * webs) + At_leg
        q_mn = sh["Av_s_min"] / (n * webs)
        return max(q_sh, q_mn), q_sh, q_mn

    n_use = inp.n_legs
    q, q_sh, q_mn = leg_demand(n_use)
    st_sel = _select_transverse(q, inp.bar_mode, inp.s, inp.d_stirrup, s_max_st)
    # Desain: tambah kaki per web bila D32 / spasi minimum tidak cukup (tidak
    # berguna bila V_n,maks terlampaui -> perbesar penampang)
    while (inp.bar_mode != BarMode.CHECK and not st_sel["ok"] and not vn_exceeded
           and n_use < inp.n_legs_max):
        n_use += 1
        q, q_sh, q_mn = leg_demand(n_use)
        st_sel = _select_transverse(q, inp.bar_mode, inp.s, inp.d_stirrup, s_max_st)
    if vn_exceeded:
        st_sel["ok"] = False
        st_sel["status"] = "V_n,maks terlampaui - perbesar penampang"
    checks.append(_check(
        "Batas atas geser, V_u/phi <= V_n,maks" if shg is not None
        else "Batas atas geser box, V_u*/phi <= V_n,maks",
        "5.7.3.3-2" if shg is not None else "5.12.5.3.8c", "kN",
        vn_demand, sh["V_n_max"], 1))
    st_sel.update({"q_shear": q_sh, "q_min": q_mn, "n_legs": n_use,
                   "vn_exceeded": vn_exceeded, "vn_demand": vn_demand,
                   "vn_max": sh["V_n_max"]})
    at_sel = None
    if tor["required"] and tor_out.get("At_s_req"):
        at_sel = _select_transverse(tor_out["At_s_req"], inp.bar_mode, inp.s_at,
                                    inp.D_at, tor_out["s_max"])
    As_need = design["A_s_req"] if design is not None else inp.A_s
    schedule = _rebar_schedule(inp, sec["geo"], tor_out, rebar, st_sel, at_sel,
                               As_need)
    if design is not None and not design["ok"]:
        checks.append(_check("Kebutuhan A_s lentur (mode desain)", "5.6.3",
                             "mm2", design["A_s_req"], 0.0, 0))
    # Baris resume yang tidak memenuhi (mis. mode cek: D-s input kurang)
    for row in schedule:
        if row.status in ("OK", "tidak perlu"):
            continue
        if row.zone in ("stirrup", "at_top", "at_bot"):
            continue  # sudah diperiksa lewat kaki sengkang / desain A_t di bawah
        ck = _check(f"Resume tulangan: {row.location} ({row.status})", "resume",
                    "mm2", row.A_req, row.A_prov, 0)
        ck.status = "NOT OK"  # mis. s > s_max atau D terlalu kecil
        checks.append(ck)
    if at_sel is not None and not at_sel["ok"]:
        ck = _check(f"Tulangan transversal torsi A_t pelat ({at_sel['status']})",
                    "C5.7.3.6.2", "mm2", at_sel["q"] * at_sel["s"], at_sel["A_bar"], 1)
        ck.status = "NOT OK"
        checks.append(ck)

    if tor["required"]:
        if not tor["be_ok"]:
            checks.append(
                _check("Tebal dinding efektif, b_e <= A_cp/p_c", "C5.7.2.1",
                       "mm", tor["b_e"], tor["be_limit"], 0)
            )

    status = "OK" if all(c.status == "OK" for c in checks) else "NOT OK"
    logger.debug("Box girder selesai: %d pemeriksaan, status %s", len(checks), status)

    out = _build_output(inp, m, sec, flex, mr, sc, sc_note, governing, Mr_gov,
                        shg, shs, tor_out, rebar, longi, checks, status)
    out.schedule = schedule
    out.capacity = _capacity_summary(inp, Mr_gov, shg, shs, tor, at_sel,
                                     Av_s_req / n_legs_total)
    out.stirrup_design = TransverseDesign(**{
        k: (_r(v, 4) if isinstance(v, float) else v) for k, v in st_sel.items()})
    if at_sel is not None:
        out.at_design = TransverseDesign(**{
            k: (_r(v, 4) if isinstance(v, float) else v) for k, v in at_sel.items()})
    if design is not None:
        out.as_design = AsDesignResult(
            target=_r(design["target"], 1), M_r0=_r(design["M_r0"], 1),
            A_s_req=_r(design["A_s_req"], 0),
            A_s_req_flex=_r(design["A_s_req_flex"], 0),
            check_long=design["check_long"], governs=design["governs"],
            steps=[AsDesignStep(
                no=i + 1, A_s=_r(s["A_s"], 0), M_r=_r(s["M_r"], 1),
                T_dem=None if s["T_dem"] is None else _r(s["T_dem"], 0),
                T_cap=None if s["T_cap"] is None else _r(s["T_cap"], 0),
                ok=s["ok"]) for i, s in enumerate(design["steps"])],
            width=_r(design["width"], 0), spacing=design["spacing"],
            n_bars=design["n_bars"], D=design["D"], bundle=design["bundle"],
            A_s_prov=_r(design["A_s_prov"], 0), ok=design["ok"],
            note=design["note"],
        )
    return out


def _capacity_summary(inp: BoxGirderInput, Mr_gov: float, shg: dict | None,
                      shs: dict | None, tor: dict, at_sel: dict | None,
                      q_shear_leg: float) -> CapacitySummary:
    """phi M_n, phi V_n, phi T_n seluruh box beserta gaya terfaktornya."""
    sign = -1.0 if inp.moment_sign == MomentSign.NEGATIVE else 1.0
    if shg is not None:
        phiVn = inp.n_webs * shg["phi_V_n"]
        A_bar, factor = shg["A_bar"], shg["cot_theta"] * shg["lambda_duct"]
    else:
        phiVn = shs["phi_V_n"]
        A_bar, factor = shs["A_bar"], 1.0  # theta = 45 deg (5.12.5.3.8d-2)
    At_s = max(0.0, A_bar / inp.s - q_shear_leg)
    # A_t harus menutup sel (C5.7.3.6.2): dibatasi A_t pelat atas/bawah. Mode
    # cek memakai D_at-s_at input; mode desain tanpa kebutuhan torsi tidak
    # memasang A_t pelat sehingga phi T_n = 0.
    if at_sel is not None:
        At_s = min(At_s, at_sel["A_bar"] / at_sel["s"])
    elif inp.bar_mode == BarMode.CHECK:
        At_s = min(At_s, _bar_area(inp.D_at) / inp.s_at)
    else:
        At_s = 0.0
    phiTn = inp.phi_v * 2 * tor["A_o"] * At_s * inp.fy * factor / 1e6
    return CapacitySummary(
        M_u=_r(sign * inp.M_u, 1), phi_M_n=_r(sign * Mr_gov, 1),
        V_u=_r(inp.V_u, 1), phi_V_n=_r(phiVn, 1), T_u=_r(inp.T_u, 1),
        phi_T_n=_r(phiTn, 1), T_lim=_r(tor["T_lim"], 1), At_s_avail=_r(At_s, 4),
    )


def _rebar_schedule(
    inp: BoxGirderInput, geo: dict, tor: dict, rb: RebarDistribution,
    st_sel: dict, at_sel: dict | None, As_need: float,
) -> list[ScheduleRow]:
    """Resume diameter-spasi semua tulangan sesuai mode (cek / spasi / diameter).

    As_need: A_s lentur yang dibutuhkan (mode desain: A_s perlu hasil iterasi;
    mode input: A_s input), dibagi kantilever/sel dengan r_kant.
    """
    rows: list[ScheduleRow] = []
    torsion = tor["required"] and rb.A_l_top is not None
    mode = inp.bar_mode

    def add(location, A_req, length, s_in, D_in, faces=1, zone="", face="outer"):
        sel = _select_bars(A_req, length, faces, mode, s_in, D_in)
        A_prov = sel["A_prov"]
        rows.append(ScheduleRow(
            location=location, length=_r(length, 0), spacing=sel["s"],
            faces=faces, A_req=_r(A_req, 0), D=sel["D"], n=sel["n"],
            bundle=sel["bundle"], A_prov=_r(A_prov, 0),
            ratio=_r(A_req / A_prov, 3) if A_prov > 0 else 0.0,
            status=sel["status"], zone=zone, face=face,
        ))

    s_sl, D_sl = inp.s_slab_bar, inp.D_slab_bar
    A_l_top = rb.A_l_top or 0.0
    A_l_bot = rb.A_l_bot or 0.0
    if rb.tension_slab == "top":
        As_cant = As_need * rb.ratio_cantilever
        add("Pelat atas - kantilever (kedua sisi)", As_cant,
            2 * geo["b_cant"], s_sl, D_sl, zone="top_cant")
        add("Pelat atas - di dalam sel (A_s + A_l)" if torsion
            else "Pelat atas - di dalam sel", As_need - As_cant + A_l_top,
            geo["b_cell_top"], s_sl, D_sl, zone="top_cell")
        if torsion:
            add("Pelat bawah (A_l)", rb.A_l_bot, inp.b_bot, s_sl, D_sl, zone="bot")
    else:
        add("Pelat bawah (A_s + A_l)" if torsion else "Pelat bawah (A_s)",
            As_need + A_l_bot, inp.b_bot, s_sl, D_sl, zone="bot")
        if torsion:
            add("Pelat atas - di dalam sel (A_l)", rb.A_l_top, geo["b_cell_top"],
                s_sl, D_sl, zone="top_cell")
    if torsion:
        # A_l didistribusikan pada web terluar dan pelat atas/bawah box
        # (5.7.3.6.3): satu lapis di muka luar web, sepanjang perimeter luar.
        add("Web kiri (A_l, muka luar)", rb.A_l_web_left, geo["l_web_cl"],
            inp.s_web_bar, inp.D_web_bar, zone="web_left")
        add("Web kanan (A_l, muka luar)", rb.A_l_web_right, geo["l_web_cl"],
            inp.s_web_bar, inp.D_web_bar, zone="web_right")

    def add_tr(location, sel, zone):
        rows.append(ScheduleRow(
            location=location, length=0.0, spacing=sel["s"], faces=1,
            A_req=_r(sel["q"] * sel["s"], 1), D=sel["D"],
            n=sel.get("n_legs", 0) if zone == "stirrup" else 0,
            A_prov=_r(sel["A_bar"], 1), ratio=_r(sel["ratio"], 3),
            status=sel["status"], zone=zone,
        ))

    # Tulangan transversal torsi A_t di pelat atas dan bawah yang membentuk sel
    # tertutup (C5.7.3.6.2, C5.12.5.3.8d), didesain terpisah dari sengkang web.
    if at_sel is not None:
        add_tr("Pelat atas - transversal torsi A_t (sel)", at_sel, "at_top")
        add_tr("Pelat bawah - transversal torsi A_t", at_sel, "at_bot")

    # Sengkang web: kebutuhan per kaki = max(geser(+torsi), minimum 5.7.2.5)
    add_tr("Sengkang web, 1 kaki", st_sel, "stirrup")
    return rows


def _rebar_distribution(
    inp: BoxGirderInput, tor: dict, Al: float | None
) -> RebarDistribution:
    """Pembagian A_l torsi ke sisi sel dan A_s sisi tarik (kantilever/sel).

    Bawaan: A_l menurut panjang sisi garis tengah sel terhadap p_h geometri;
    A_s pelat atas menurut lebar kantilever terhadap lebar pelat atas.
    """
    ratios_manual = inp.Al_ratio_top is not None
    if ratios_manual:
        r_top, r_bot = inp.Al_ratio_top, inp.Al_ratio_bot
        r_wl, r_wr = inp.Al_ratio_web_left, inp.Al_ratio_web_right
    else:
        ph_geo = tor["p_h_geo"]
        r_top = tor["w_top_cl"] / ph_geo
        r_bot = tor["w_bot_cl"] / ph_geo
        r_wl = r_wr = tor["l_web_cl"] / ph_geo

    if inp.moment_sign == MomentSign.NEGATIVE:
        tension_slab = "top"
        As_manual = inp.As_ratio_cantilever is not None
        r_cant = (
            inp.As_ratio_cantilever
            if As_manual
            else 2 * box_geometry(inp)["b_cant"] / inp.b_top
        )
    else:
        tension_slab = "bot"
        As_manual = False
        r_cant = 0.0

    A_s_cant = inp.A_s * r_cant
    A_s_cell = inp.A_s - A_s_cant
    parts = {"top": None, "bot": None, "wl": None, "wr": None}
    if Al is not None:
        parts = {
            "top": Al * r_top, "bot": Al * r_bot,
            "wl": Al * r_wl, "wr": Al * r_wr,
        }
    A_l_tension = parts[tension_slab] or 0.0

    def rd(x: float | None) -> float | None:
        return None if x is None else _r(x, 0)

    return RebarDistribution(
        tension_slab=tension_slab,
        Al_ratios_manual=ratios_manual,
        ratio_top=_r(r_top, 4), ratio_bot=_r(r_bot, 4),
        ratio_web_left=_r(r_wl, 4), ratio_web_right=_r(r_wr, 4),
        A_l_top=rd(parts["top"]), A_l_bot=rd(parts["bot"]),
        A_l_web_left=rd(parts["wl"]), A_l_web_right=rd(parts["wr"]),
        As_ratio_manual=As_manual,
        ratio_cantilever=_r(r_cant, 4),
        A_s_cantilever=_r(A_s_cant, 0),
        A_s_cell=_r(A_s_cell, 0),
        A_s_tension_total=_r(A_s_cell + A_l_tension, 0),
    )


# ─── PEMBENTUKAN OUTPUT (PEMBULATAN) ────────────────────────────────────────


def _build_output(
    inp: BoxGirderInput,
    m: dict,
    sec: dict,
    flex: dict,
    mr: dict,
    sc: dict | None,
    sc_note: str | None,
    governing: str,
    Mr_gov: float,
    shg: dict | None,
    shs: dict | None,
    tor: dict,
    rebar: RebarDistribution,
    longi: dict | None,
    checks: list[CheckItem],
    status: str,
) -> BoxGirderOutput:
    material = MaterialResult(
        alpha1=_r(m["alpha1"], 3), beta1=_r(m["beta1"], 3), k=_r(m["k"], 3),
        fpy=_r(m["fpy"], 1), fr=_r(m["fr"], 3), Ec=_r(m["Ec"], 0),
        sqrt_fc=_r(m["sqrt_fc"], 3),
    )
    section = SectionResult(
        A_g=_r(sec["A_g"], 0), y_t=_r(sec["y_t"], 1), y_b=_r(sec["y_b"], 1),
        I_g=_r(sec["I_g"], 0), b_comp=sec["b_comp"], hf=sec["hf"],
        b_w=sec["b_w"], t_tension_slab=sec["t_tension_slab"],
        A_ps=_r(sec["A_ps"], 0), d_p=_r(sec["d_p"], 1), d_t=_r(sec["d_t"], 1),
        P_e=_r(sec["P_e"], 1), e=_r(sec["e"], 1),
        y_tension=_r(sec["y_tension"], 1), S_tension=_r(sec["S_tension"], 0),
        A_g_geo=_r(sec["A_g_geo"], 0), I_g_geo=_r(sec["I_g_geo"], 0),
        y_t_geo=_r(sec["y_t_geo"], 1), A_g_is_override=sec["A_g_is_override"],
        I_g_is_override=sec["I_g_is_override"],
        y_t_is_override=sec["y_t_is_override"],
        S_is_override=sec["S_is_override"], S_top=inp.S_top_override,
        S_bot=inp.S_bot_override, y_ps=_r(sec["y_ps"], 1),
        y_p_c=_r(sec["y_p_c"], 1), multi_tendon=inp.tendons is not None,
        f_pe_avg=_r(sec["f_pe_avg"], 2), y_ps_P=_r(sec["y_ps_P"], 1),
        fpe_per_tendon=inp.tendons is not None
        and any(td.f_pe is not None for td in inp.tendons),
        tendon_rows=[] if inp.tendons is None else [
            {"id": td.id, "A_ps": td.A_ps, "y_p": td.y_p, "x_p": td.x_p,
             "f_pe": td.f_pe if td.f_pe is not None else inp.fpe,
             "f_pe_global": td.f_pe is None,
             "d_p": _r(inp.h - td.y_p if inp.moment_sign == MomentSign.NEGATIVE
                       else td.y_p, 1)}
            for td in inp.tendons
        ],
        b_cant=_r(sec["geo"]["b_cant"], 1), b_cell_top=_r(sec["geo"]["b_cell_top"], 1),
        psi_deg=_r(math.degrees(sec["geo"]["psi"]), 3),
        t_web_h=_r(sec["geo"]["t_h"], 1), A_outer=_r(sec["A_outer"], 0),
        A_void=_r(sec["A_void"], 0),
    )
    flexure = FlexureApproxResult(
        As_used=flex["As_used"], c_rect=_r(flex["c_rect"], 1),
        a_rect=_r(flex["a_rect"], 1), is_rectangular=flex["is_rectangular"],
        c=_r(flex["c"], 1), a=_r(flex["a"], 1), fps=_r(flex["fps"], 1),
        c_over_ds=None if flex["c_over_ds"] is None else _r(flex["c_over_ds"], 3),
        fs_yield_valid=flex["fs_yield_valid"], M_n=_r(flex["M_n"], 1),
        eps_t=_r(flex["eps_t"], 5), phi=_r(flex["phi"], 3), M_r=_r(flex["M_r"], 1),
    )
    min_reinf = MinReinfResult(
        gamma1=mr["gamma1"], gamma2=mr["gamma2"], gamma3=mr["gamma3"],
        fcpe=_r(mr["fcpe"], 3), fcpe_geo=_r(mr["fcpe_geo"], 3),
        fcpe_is_override=mr["fcpe_is_override"],
        M_cr=_r(mr["M_cr"], 1), M_min=_r(mr["M_min"], 1),
    )

    sc_out = None
    if sc is not None:
        f = sc["force"]
        sc_out = StrainCompatResult(
            eps_pe=_r(sc["eps_pe"], 8), eps_de=_r(sc["eps_de"], 8),
            r2=_r(sc["r2"], 0), c=_r(f["c"], 1), a=_r(f["a"], 1),
            A_c=_r(f["Ac"], 0), C=_r(f["Cc"] / 1e3, 1), y_C=_r(f["yc"], 1),
            T=_r(f["T"] / 1e3, 1),
            iterations=[
                SCIteration(no=i + 1, c=_r(x["c"], 2), C=_r(x["C"] / 1e3, 1),
                            T=_r(x["T"] / 1e3, 1), ratio=_r(x["C"] / x["T"], 4))
                for i, x in enumerate(sc["log"])
            ],
            n_iter=len(sc["log"]),
            layers=[
                SCLayer(name=x["name"], kind=x["kind"], A=_r(x["A"], 0),
                        d=_r(x["d"], 1), e0=_r(x["e0"], 8), d_eps=_r(x["d_eps"], 8),
                        eps=_r(x["eps"], 8), f=_r(x["f"], 1), T=_r(x["T"] / 1e3, 1))
                for x in f["res"]
            ],
            M_n=_r(sc["M_n"], 1), d_t=_r(sc["d_t"], 1), eps_t=_r(sc["eps_t"], 5),
            phi=_r(sc["phi"], 3), M_r=_r(sc["M_r"], 1),
            stress_block=_r(m["alpha1"] * inp.fc, 2),
            diff_pct=_r((sc["M_r"] / flex["M_r"] - 1) * 100, 1),
        )

    shg_out = None
    if shg is not None:
        shg_out = ShearGeneralResult(
            V_u_web=_r(shg["V_u_web"], 1), V_p_web=_r(shg["V_p_web"], 1),
            M_u_web=_r(shg["M_u_web"], 1), d_e=_r(shg["d_e"], 1),
            d_v=_r(shg["d_v"], 1), d_v_cands=[_r(x, 1) for x in shg["d_v_cands"]],
            b_v=_r(shg["b_v"], 1), lambda_duct=_r(shg["lambda_duct"], 4),
            V_shear_eps=_r(shg["V_shear_eps"], 1),
            eps_s_num=_r(shg["eps_s_num"], 0), eps_s_den=_r(shg["eps_s_den"], 0),
            eps_s_raw=_r(shg["eps_s_raw"], 8), eps_s=_r(shg["eps_s"], 8),
            theta=_r(shg["theta"], 2), beta=_r(shg["beta"], 4),
            cot_theta=_r(shg["cot_theta"], 4), V_c=_r(shg["V_c"], 1),
            transverse_required=shg["transverse_required"],
            transverse_limit=_r(shg["transverse_limit"], 1),
            Av_s_req=_r(shg["Av_s_req"], 4), A_bar=_r(shg["A_bar"], 1),
            Av_s_prov=_r(shg["Av_s_prov"], 4), V_s=_r(shg["V_s"], 1),
            V_n_sum=_r(shg["V_c"] + shg["V_s"] + shg["V_p_web"], 1),
            V_n=_r(shg["V_n"], 1),
            V_n_max=_r(shg["V_n_max"], 1), phi_V_n=_r(shg["phi_V_n"], 1),
            v_u=_r(shg["v_u"], 3), s_max=_r(shg["s_max"], 0),
            Av_s_min=_r(shg["Av_s_min"], 4),
            ratio=_r(shg["V_u_web"] / shg["phi_V_n"], 3),
        )

    shs_out = None
    if shs is not None:
        shs_out = ShearSegmentalResult(
            d=_r(shs["d"], 1), b_v=_r(shs["b_v"], 1), f_pc=_r(shs["f_pc"], 3),
            K_raw=_r(shs["K_raw"], 4), K=_r(shs["K"], 4),
            V_u_star=_r(shs["V_u_star"], 1), V_c=_r(shs["V_c"], 1),
            transverse_required=shs["transverse_required"],
            transverse_limit=_r(shs["transverse_limit"], 1),
            Av_s_req=_r(shs["Av_s_req"], 4), A_bar=_r(shs["A_bar"], 1),
            Av_s_prov=_r(shs["Av_s_prov"], 4), V_s=_r(shs["V_s"], 1),
            V_n_sum=_r(shs["V_c"] + shs["V_s"], 1), V_n_max=_r(shs["V_n_max"], 1),
            V_n=_r(shs["V_n"], 1), phi_V_n=_r(shs["phi_V_n"], 1),
            v_u=_r(shs["v_u"], 3), s_max=_r(shs["s_max"], 0),
            Av_s_min=_r(shs["Av_s_min"], 4),
            ratio=_r(shs["V_u_star"] / shs["phi_V_n"], 3),
        )

    digits = {
        "A_o": 0, "p_h": 1, "A_cp": 0, "p_c": 1, "b_e": 1, "be_limit": 1,
        "f_pc": 3, "K": 4, "T_cr": 1, "T_lim": 1, "V_eff": 1, "At_s_req": 4,
        "Av_s_shear": 4, "Av_s_per_leg": 4, "leg_req": 4, "leg_prov": 4,
        "s_max": 0, "V_s_web": 1,
        "V_n_web": 1, "phi_V_n_web": 1, "stress_combo": 3, "stress_limit": 3,
        "A_l": 0, "w_top_cl": 1, "w_bot_cl": 1, "h_cl": 1, "l_web_cl": 1,
        "A_o_geo": 0, "p_h_geo": 1,
        "A_cp_geo": 0, "p_c_geo": 1, "b_e_geo": 1,
    }
    torsion = TorsionResult(**{
        k: (_r(v, digits[k]) if k in digits and isinstance(v, float) else v)
        for k, v in tor.items()
    })

    longi_out = None
    if longi is not None:
        longi_out = LongitudinalResult(
            V_s_total=_r(longi["V_s_total"], 1), phi_f=_r(longi["phi_f"], 3),
            demand=_r(longi["demand"], 1), capacity=_r(longi["capacity"], 1),
            ratio=_r(longi["demand"] / longi["capacity"], 3)
            if longi["capacity"] > 0 else (0.0 if longi["demand"] <= 0 else 999.0),
        )

    return BoxGirderOutput(
        material=material, section=section, flexure=flexure, min_reinf=min_reinf,
        strain_compat=sc_out, strain_compat_note=sc_note,
        flexure_governing=governing, M_r_governing=_r(Mr_gov, 1),
        shear_general=shg_out, shear_segmental=shs_out, torsion=torsion,
        rebar=rebar, longitudinal=longi_out, checks=checks, status=status,
    )
