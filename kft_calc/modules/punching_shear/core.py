"""
Logika matematis murni untuk perhitungan punching shear pilecap.

Referensi:
    - AASHTO LRFD Bridge Design Specifications 2020
    - AASHTO Eq. 5.12.8.6.3-1 — Nominal punching shear capacity

Dokumen verifikasi:
    Punching Shear Pilecap.cpd (CalcPad, terverifikasi oleh User)

LARANGAN:
    - Tidak ada I/O (print, file read/write) di dalam fungsi perhitungan.
    - Semua parameter input dinamis dari User.
"""

import logging
import math
import warnings
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)


# ─── ENUMS ──────────────────────────────────────────────────────────────────


class PilePosition(str, Enum):
    """Posisi tiang pada pilecap — menentukan formula b_o."""

    CORNER = "corner"
    EDGE = "edge"
    INNER = "inner"


# ─── INPUT MODEL ────────────────────────────────────────────────────────────


class PunchingShearInput(BaseModel):
    """Model input untuk perhitungan punching shear pilecap.

    Semua parameter wajib diisi oleh user kecuali cover (default 50mm)
    dan pile_position (default CORNER).
    """

    P_u: float = Field(
        ...,
        gt=0,
        description="Beban aksial terfaktor pada tiang (kN)",
    )
    fc: float = Field(
        ...,
        gt=0,
        le=100,
        description="Kuat tekan beton f'c (MPa)",
    )
    D: float = Field(
        ...,
        gt=0,
        description="Diameter tiang pancang (mm)",
    )
    t: float = Field(
        ...,
        gt=0,
        description="Tebal pilecap (mm)",
    )
    cover: float = Field(
        default=50.0,
        gt=0,
        lt=500,
        description="Selimut beton (mm)",
    )
    a_1: float = Field(
        ...,
        gt=0,
        description=(
            "Jarak dari tepi pile ke tepi pilecap arah 1 (mm). "
            "Input langsung oleh user."
        ),
    )
    a_2: float = Field(
        ...,
        gt=0,
        description=(
            "Jarak dari tepi pile ke tepi pilecap arah 2 (mm). "
            "Input langsung oleh user."
        ),
    )
    pile_position: PilePosition = Field(
        default=PilePosition.CORNER,
        description="Posisi tiang: corner, edge, atau inner",
    )
    b_o_override: float | None = Field(
        default=None,
        gt=0,
        description=(
            "Override manual untuk b_o (mm). Jika diisi, "
            "menimpa perhitungan b_o otomatis. "
            "Gunakan untuk kasus khusus seperti overlap pile."
        ),
    )

    @field_validator("fc")
    @classmethod
    def fc_must_be_standard_grade(cls, v: float) -> float:
        """Peringatan jika f'c bukan mutu beton standar."""
        standard_grades = [20, 25, 30, 35, 40, 45, 50, 55, 60]
        if not any(abs(v - g) < 1.0 for g in standard_grades):
            warnings.warn(
                f"Nilai f'c={v} MPa tidak termasuk mutu beton standar. "
                "Pastikan nilai ini benar.",
                UserWarning,
                stacklevel=2,
            )
        return v

    @model_validator(mode="after")
    def cover_must_be_less_than_thickness(self) -> "PunchingShearInput":
        """Selimut beton harus lebih kecil dari tebal pilecap."""
        if self.cover >= self.t:
            raise ValueError(
                f"Selimut beton ({self.cover} mm) harus lebih kecil "
                f"dari tebal pilecap ({self.t} mm)."
            )
        return self


# ─── OUTPUT MODEL ───────────────────────────────────────────────────────────


class PunchingShearOutput(BaseModel):
    """Model output perhitungan punching shear pilecap.

    Semua field merupakan hasil kalkulasi — tidak ada yang diisi manual.
    """

    # Properti geometri tiang
    A: float = Field(..., description="Luas penampang tiang (mm2)")
    c_1: float = Field(..., description="Equivalent pile width arah 1 (mm)")
    c_2: float = Field(..., description="Equivalent pile width arah 2 (mm)")

    # Properti pilecap
    d_v: float = Field(..., description="Effective depth pilecap (mm)")

    # Critical section
    a_1: float = Field(
        ...,
        description="Jarak tepi pile ke tepi pilecap arah 1 (mm)",
    )
    a_2: float = Field(
        ...,
        description="Jarak tepi pile ke tepi pilecap arah 2 (mm)",
    )
    b_o: float = Field(
        ...,
        description="Panjang penampang kritis / critical section (mm)",
    )
    b_o_is_override: bool = Field(
        ...,
        description="True jika b_o menggunakan nilai override manual",
    )

    # Rasio & faktor
    beta_c: float = Field(
        ...,
        description="Rasio sisi panjang/pendek tiang = max(c1,c2)/min(c1,c2)",
    )
    phi_V: float = Field(
        ...,
        description="Shear reduction factor (selalu 0.75)",
    )

    # Kapasitas geser (kN)
    V_n1: float = Field(
        ...,
        description="Nominal punching shear capacity 1 (kN) — Eq. 5.12.8.6.3-1",
    )
    V_n_max: float = Field(
        ...,
        description="Max nominal punching shear capacity (kN)",
    )
    V_n: float = Field(
        ...,
        description="Governing nominal capacity = min(V_n1, V_n_max) (kN)",
    )
    V_r: float = Field(
        ...,
        description="Punching shear capacity = phi_V * V_n (kN)",
    )

    # Utilitas & status
    utilization_ratio: float = Field(
        ...,
        description="Rasio utilisasi = P_u / V_r",
    )
    status: str = Field(
        ...,
        description="'OK' jika V_r >= P_u, 'NOT OK' sebaliknya",
    )
    pile_position: str = Field(
        ...,
        description="Posisi tiang yang digunakan (corner/edge/inner)",
    )


# ─── FUNGSI KALKULASI UTAMA ─────────────────────────────────────────────────


def _calculate_b_o(
    c_1: float,
    c_2: float,
    d_v: float,
    a_1: float,
    a_2: float,
    position: PilePosition,
) -> float:
    """Hitung panjang penampang kritis berdasarkan posisi tiang.

    Args:
        c_1: Equivalent pile width arah 1 (mm).
        c_2: Equivalent pile width arah 2 (mm).
        d_v: Effective depth (mm).
        a_1: Jarak tepi pile ke tepi pilecap arah 1 (mm).
        a_2: Jarak tepi pile ke tepi pilecap arah 2 (mm).
        position: Posisi tiang pada pilecap.

    Returns:
        b_o dalam mm.
    """
    if position == PilePosition.CORNER:
        # Tiang ujung: dua sisi terbuka
        return a_1 + c_1 + d_v + a_2 + c_2
    elif position == PilePosition.EDGE:
        # Tiang tepi: satu sisi terbuka
        # 2x sisi tegak lurus edge + 1x garis sejajar edge
        return 2 * a_1 + 2 * c_1 + 2 * d_v + c_2
    else:
        # Tiang dalam: full perimeter
        return 2 * (c_1 + d_v) + 2 * (c_2 + d_v)


def calculate_punching_shear(
    inputs: PunchingShearInput,
) -> PunchingShearOutput:
    """
    Menghitung kapasitas punching shear pilecap.

    Referensi:
        AASHTO LRFD Bridge Design Specifications 2020:
        - Eq. 5.12.8.6.3-1 — Nominal punching shear capacity

    Args:
        inputs: Model input tervalidasi berisi parameter geometri,
                material, dan posisi tiang.

    Returns:
        Model output berisi kapasitas geser, utilization ratio,
        dan status.
    """
    # ── Properti Geometri Tiang ──
    A = 0.25 * math.pi * inputs.D**2
    c_1 = math.sqrt(A)  # Equivalent pile width
    c_2 = math.sqrt(A)  # Sama untuk tiang bundar

    # ── Effective Depth ──
    d_v = inputs.t - inputs.cover

    # ── Critical Section ──
    a_1 = inputs.a_1
    a_2 = inputs.a_2

    # b_o: gunakan override jika ada, else hitung berdasarkan posisi
    if inputs.b_o_override is not None:
        b_o = inputs.b_o_override
        b_o_is_override = True
    else:
        b_o = _calculate_b_o(c_1, c_2, d_v, a_1, a_2, inputs.pile_position)
        b_o_is_override = False

    # ── Rasio Sisi Tiang ──
    beta_c = max(c_1, c_2) / min(c_1, c_2)

    # ── Shear Reduction Factor ──
    phi_V = 0.75

    # ── Nominal Punching Shear Capacity ──
    # AASHTO Eq. 5.12.8.6.3-1
    # Rumus dalam MPa dan mm → hasil dalam N → konversi ke kN
    V_n1_N = (0.17 + 0.33 / beta_c) * math.sqrt(inputs.fc) * b_o * d_v
    V_n1 = V_n1_N / 1000  # N → kN

    # Max nominal capacity
    V_n_max_N = 0.33 * math.sqrt(inputs.fc) * b_o * d_v
    V_n_max = V_n_max_N / 1000  # N → kN

    # Governing nominal
    V_n = min(V_n1, V_n_max)

    # ── Punching Shear Capacity ──
    V_r = phi_V * V_n

    # ── Status ──
    utilization_ratio = inputs.P_u / V_r if V_r > 0 else float("inf")
    status = "OK" if V_r >= inputs.P_u else "NOT OK"

    return PunchingShearOutput(
        A=round(A, 0),
        c_1=round(c_1, 1),
        c_2=round(c_2, 1),
        d_v=round(d_v, 1),
        a_1=round(a_1, 1),
        a_2=round(a_2, 1),
        b_o=round(b_o, 1),
        b_o_is_override=b_o_is_override,
        beta_c=round(beta_c, 4),
        phi_V=phi_V,
        V_n1=round(V_n1, 1),
        V_n_max=round(V_n_max, 1),
        V_n=round(V_n, 1),
        V_r=round(V_r, 1),
        utilization_ratio=round(utilization_ratio, 4),
        status=status,
        pile_position=inputs.pile_position.value,
    )
