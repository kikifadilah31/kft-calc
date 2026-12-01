"""
Logika matematis murni untuk perhitungan tulangan confinement pier bundar.

Referensi:
    - AASHTO LRFD Bridge Design Specifications
    - AASHTO Art. 5.11.4.1.4 — Persyaratan confinement zona sendi plastis
    - AASHTO Eq. 5.6.4.6-1  — Rasio volumetrik tulangan spiral umum
    - AASHTO Art. 5.11.4.1.5 — Batas spasi maksimum tulangan transversal

Dokumen verifikasi:
    confinement.typ (terverifikasi oleh User)

LARANGAN:
    - Tidak ada I/O (print, file read/write) di dalam fungsi calculate_metrics.
    - Tidak ada hardcoded mutu material — semua input dinamis dari User.
"""

import logging
import math
import warnings

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


# ─── INPUT MODEL ────────────────────────────────────────────────────────────


class ConfinementInput(BaseModel):
    """Model input untuk perhitungan tulangan confinement pier bundar.

    Semua parameter wajib diisi oleh user. Tidak ada default hardcoded
    untuk mutu material.
    """

    fc: float = Field(
        ...,
        gt=0,
        le=100,
        description="Kuat tekan beton f'c (MPa)",
    )
    fyh: float = Field(
        ...,
        gt=0,
        le=1000,
        description="Tegangan leleh tulangan transversal fyh (MPa)",
    )
    D: float = Field(
        ...,
        gt=0,
        description="Diameter kolom bundar (mm)",
    )
    cover: float = Field(
        ...,
        gt=0,
        lt=200,
        description="Selimut beton (mm)",
    )
    d_sp: float = Field(
        ...,
        gt=0,
        description="Diameter tulangan spiral (mm)",
    )

    @field_validator("fc")
    @classmethod
    def fc_must_be_standard_grade(cls, v: float) -> float:
        """Peringatan jika f'c bukan mutu beton standar SNI."""
        standard_grades = [20, 25, 30, 35, 40, 45, 50, 55, 60]
        if not any(abs(v - g) < 1.0 for g in standard_grades):
            warnings.warn(
                f"Nilai f'c={v} MPa tidak termasuk mutu beton standar. "
                "Pastikan nilai ini benar.",
                UserWarning,
                stacklevel=2,
            )
        return v

    @field_validator("cover")
    @classmethod
    def cover_must_be_less_than_radius(cls, v: float, info) -> float:
        """Selimut beton tidak boleh >= setengah diameter kolom."""
        data = info.data
        if "D" in data and v >= data["D"] / 2:
            raise ValueError(
                f"Selimut beton ({v} mm) harus lebih kecil dari "
                f"setengah diameter kolom ({data['D'] / 2} mm)."
            )
        return v


# ─── OUTPUT MODEL ───────────────────────────────────────────────────────────


class ConfinementOutput(BaseModel):
    """Model output perhitungan tulangan confinement pier bundar.

    Semua field merupakan hasil kalkulasi — tidak ada yang diisi manual.
    """

    # Properti penampang
    dc: float = Field(..., description="Diameter inti kolom (mm)")
    Ag: float = Field(..., description="Luas penampang kotor kolom (mm²)")
    Ac: float = Field(..., description="Luas inti kolom (mm²)")

    # Rasio volumetrik
    rho_s1: float = Field(
        ...,
        description="Rasio volumetrik — AASHTO Eq. 5.11.4.1.4-1",
    )
    rho_s2: float = Field(
        ...,
        description="Rasio volumetrik — AASHTO Eq. 5.6.4.6-1",
    )
    rho_s_req: float = Field(
        ...,
        description="Rasio volumetrik penentu = max(rho_s1, rho_s2)",
    )

    # Batas spasi
    s_max1: float = Field(
        ...,
        description="Batas spasi maks 1 = D/4 (mm)",
    )
    s_max2: float = Field(
        ...,
        description="Batas spasi maks 2 = 100 mm (≈4 in)",
    )
    s_max: float = Field(
        ...,
        description="Batas spasi aktual = min(s_max1, s_max2) (mm)",
    )

    # Tulangan spiral
    Asp: float = Field(
        ...,
        description="Luas penampang satu kaki tulangan spiral (mm²)",
    )
    s_req: float = Field(
        ...,
        description="Spasi berdasarkan rasio volumetrik (mm)",
    )
    s_design: float = Field(
        ...,
        description="Spasi desain akhir = min(s_req, s_max) (mm)",
    )

    # Status dan governing equation
    status: str = Field(
        ...,
        description="'OK' jika s_design >= 25mm, 'NOT OK' jika < 25mm",
    )
    governing_eq: str = Field(
        ...,
        description="Persamaan penentu (governing equation)",
    )


# ─── FUNGSI KALKULASI UTAMA ─────────────────────────────────────────────────


def calculate_metrics(inputs: ConfinementInput) -> ConfinementOutput:
    """
    Menghitung kebutuhan tulangan confinement pier bundar.

    Referensi:
        AASHTO LRFD Bridge Design Specifications:
        - Art. 5.11.4.1.4 — Rasio volumetrik confinement zona sendi plastis
        - Eq. 5.6.4.6-1  — Rasio volumetrik tulangan spiral umum
        - Art. 5.11.4.1.5 — Batas spasi maksimum

    Args:
        inputs: Model input tervalidasi berisi parameter geometri dan material.

    Returns:
        Model output berisi rasio volumetrik, spasi desain, dan status.

    Raises:
        ValidationError: Jika `inputs` tidak memenuhi constraint Pydantic.
    """
    # ── Properti Penampang ──
    dc = inputs.D - 2 * inputs.cover
    Ag = math.pi * inputs.D**2 / 4
    Ac = math.pi * dc**2 / 4

    # ── Rasio Volumetrik ──
    # AASHTO Eq. 5.11.4.1.4-1: Syarat confinement zona sendi plastis
    rho_s1 = 0.12 * inputs.fc / inputs.fyh

    # AASHTO Eq. 5.6.4.6-1: Syarat umum kolom dengan tulangan spiral
    rho_s2 = 0.45 * (Ag / Ac - 1) * (inputs.fc / inputs.fyh)

    # Rasio penentu (governing)
    rho_s_req = max(rho_s1, rho_s2)

    # ── Batas Spasi Maksimum ──
    # AASHTO Art. 5.11.4.1.5
    s_max1 = inputs.D / 4  # Seperempat dimensi terkecil
    s_max2 = 100.0  # 4.0 in ≈ 100 mm (batas absolut)
    s_max = min(s_max1, s_max2)

    # ── Evaluasi Spasi Tulangan ──
    Asp = math.pi * inputs.d_sp**2 / 4
    s_req = 4 * Asp / (dc * rho_s_req)
    s_design = min(s_req, s_max)

    # ── Status ──
    # s_design >= 25 mm untuk kemudahan pelaksanaan (constructability)
    status = "OK" if s_design >= 25 else "NOT OK"

    # ── Governing Equation ──
    governing_eq = (
        "AASHTO Eq. 5.11.4.1.4-1" if rho_s1 >= rho_s2 else "AASHTO Eq. 5.6.4.6-1"
    )

    return ConfinementOutput(
        dc=round(dc, 1),
        Ag=round(Ag, 0),
        Ac=round(Ac, 0),
        rho_s1=round(rho_s1, 5),
        rho_s2=round(rho_s2, 5),
        rho_s_req=round(rho_s_req, 5),
        s_max1=round(s_max1, 1),
        s_max2=round(s_max2, 1),
        s_max=round(s_max, 1),
        Asp=round(Asp, 1),
        s_req=round(s_req, 1),
        s_design=round(s_design, 1),
        status=status,
        governing_eq=governing_eq,
    )
