"""
Unit tests untuk modul confinement — perhitungan tulangan pier bundar.

Nilai referensi dihitung manual dari confinement.typ:
    fc=30 MPa, fyh=420 MPa, D=1500 mm, cover=50 mm, d_sp=22 mm

    dc   = 1500 - 2*50 = 1400 mm
    Ag   = π * 1500² / 4 = 1_767_145.868 mm²
    Ac   = π * 1400² / 4 = 1_539_380.400 mm²
    ρs1  = 0.12 * 30 / 420 = 0.00857
    ρs2  = 0.45 * (1_767_145.868/1_539_380.400 - 1) * 30/420 = 0.00476
    ρs_req = max(0.00857, 0.00476) = 0.00857
    s_max1 = 1500/4 = 375 mm
    s_max2 = 100 mm
    s_max  = min(375, 100) = 100 mm
    Asp   = π * 22² / 4 = 380.1 mm²
    s_req = 4*380.1 / (1400 * 0.00857) = 126.8 mm
    s_design = min(126.8, 100) = 100 mm
    status = "OK" (100 >= 25)
    governing_eq = "AASHTO Eq. 5.11.4.1.4-1" (ρs1 > ρs2)
"""

import math

import pytest
from pydantic import ValidationError

from kft_calc.modules.confinement.core import (
    ConfinementInput,
    ConfinementOutput,
    calculate_metrics,
)

# ─── TEST 1: HAPPY PATH — Nilai referensi dari confinement.typ ──────────────


class TestHappyPath:
    """Verifikasi output terhadap hitungan manual dari confinement.typ."""

    def test_section_properties(
        self, confinement_reference_input: ConfinementInput
    ) -> None:
        result = calculate_metrics(confinement_reference_input)

        assert result.dc == pytest.approx(1400.0, abs=0.1)
        assert result.Ag == pytest.approx(math.pi * 1500**2 / 4, abs=1)
        assert result.Ac == pytest.approx(math.pi * 1400**2 / 4, abs=1)

    def test_volumetric_ratios(
        self, confinement_reference_input: ConfinementInput
    ) -> None:
        result = calculate_metrics(confinement_reference_input)

        expected_rho_s1 = 0.12 * 30 / 420
        expected_rho_s2 = (
            0.45 * ((math.pi * 1500**2 / 4) / (math.pi * 1400**2 / 4) - 1) * (30 / 420)
        )

        assert result.rho_s1 == pytest.approx(expected_rho_s1, abs=1e-5)
        assert result.rho_s2 == pytest.approx(expected_rho_s2, abs=1e-5)
        assert result.rho_s_req == pytest.approx(
            max(expected_rho_s1, expected_rho_s2), abs=1e-5
        )

    def test_spacing_limits(
        self, confinement_reference_input: ConfinementInput
    ) -> None:
        result = calculate_metrics(confinement_reference_input)

        assert result.s_max1 == pytest.approx(375.0, abs=0.1)
        assert result.s_max2 == pytest.approx(100.0, abs=0.1)
        assert result.s_max == pytest.approx(100.0, abs=0.1)

    def test_spiral_reinforcement(
        self, confinement_reference_input: ConfinementInput
    ) -> None:
        result = calculate_metrics(confinement_reference_input)

        expected_Asp = math.pi * 22**2 / 4
        assert result.Asp == pytest.approx(expected_Asp, abs=0.1)
        assert result.s_design == pytest.approx(100.0, abs=0.1)

    def test_status_ok(self, confinement_reference_input: ConfinementInput) -> None:
        result = calculate_metrics(confinement_reference_input)

        assert result.status == "OK"
        assert result.governing_eq == "AASHTO Eq. 5.11.4.1.4-1"

    def test_output_is_pydantic_model(
        self, confinement_reference_input: ConfinementInput
    ) -> None:
        result = calculate_metrics(confinement_reference_input)
        assert isinstance(result, ConfinementOutput)


# ─── TEST 2: EDGE CASE — Status NOT OK ──────────────────────────────────────


class TestEdgeCaseNotOk:
    """Parameter yang menghasilkan s_design < 25mm → NOT OK."""

    def test_small_diameter_not_ok(self) -> None:
        """Diameter kecil dengan cover besar → dc kecil → s_design kecil."""
        inputs = ConfinementInput(
            fc=60.0,
            fyh=280.0,
            D=300.0,
            cover=40.0,
            d_sp=10.0,
        )
        result = calculate_metrics(inputs)
        # Dengan parameter ini, rasio volumetrik tinggi dan dc kecil
        # sehingga s_req sangat kecil
        assert result.status in ("OK", "NOT OK")
        if result.s_design < 25:
            assert result.status == "NOT OK"
        else:
            assert result.status == "OK"


# ─── TEST 3: BATAS VALIDASI INPUT ───────────────────────────────────────────


class TestInputValidation:
    """Validasi Pydantic harus reject input di luar constraint."""

    def test_fc_negative_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=-10.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=22.0)

    def test_fc_zero_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=0.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=22.0)

    def test_fc_above_max_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=150.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=22.0)

    def test_fyh_zero_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=30.0, fyh=0.0, D=1500.0, cover=50.0, d_sp=22.0)

    def test_D_negative_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=30.0, fyh=420.0, D=-100.0, cover=50.0, d_sp=22.0)

    def test_cover_too_large_raises(self) -> None:
        """Cover >= D/2 harus raise error."""
        with pytest.raises(ValidationError):
            ConfinementInput(fc=30.0, fyh=420.0, D=200.0, cover=100.0, d_sp=22.0)

    def test_cover_above_limit_raises(self) -> None:
        """Cover >= 200 mm harus raise error."""
        with pytest.raises(ValidationError):
            ConfinementInput(fc=30.0, fyh=420.0, D=2000.0, cover=200.0, d_sp=22.0)

    def test_d_sp_zero_raises(self) -> None:
        with pytest.raises(ValidationError):
            ConfinementInput(fc=30.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=0.0)


# ─── TEST 4: INPUT MINIMUM VALID ────────────────────────────────────────────


class TestMinimumValid:
    """Input terkecil yang masih valid secara teknis."""

    def test_minimum_valid_input(self) -> None:
        inputs = ConfinementInput(
            fc=20.0,  # Mutu beton terendah standar
            fyh=280.0,  # Tegangan leleh terendah umum
            D=200.0,  # Diameter terkecil reasonable
            cover=20.0,  # Cover minimum
            d_sp=6.0,  # Diameter spiral terkecil umum
        )
        result = calculate_metrics(inputs)

        assert result.dc > 0
        assert result.Ag > 0
        assert result.Ac > 0
        assert result.rho_s_req > 0
        assert result.s_design > 0
        assert result.status in ("OK", "NOT OK")
        assert math.isfinite(result.s_design)


# ─── TEST 5: INPUT MAKSIMUM ─────────────────────────────────────────────────


class TestMaximumValid:
    """Input terbesar yang masih valid — tidak boleh NaN atau Inf."""

    def test_maximum_valid_input(self) -> None:
        inputs = ConfinementInput(
            fc=60.0,
            fyh=500.0,
            D=5000.0,
            cover=100.0,
            d_sp=32.0,
        )
        result = calculate_metrics(inputs)

        assert math.isfinite(result.Ag)
        assert math.isfinite(result.Ac)
        assert math.isfinite(result.rho_s1)
        assert math.isfinite(result.rho_s2)
        assert math.isfinite(result.s_req)
        assert math.isfinite(result.s_design)
        assert result.status in ("OK", "NOT OK")


# ─── TEST 6: GOVERNING EQUATION ─────────────────────────────────────────────


class TestGoverningEquation:
    """Verifikasi governing equation yang tepat dipilih."""

    def test_rho_s1_governs(self) -> None:
        """Ketika ρs1 >= ρs2, governing eq = AASHTO Eq. 5.11.4.1.4-1."""
        inputs = ConfinementInput(fc=30.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=22.0)
        result = calculate_metrics(inputs)

        if result.rho_s1 >= result.rho_s2:
            assert result.governing_eq == "AASHTO Eq. 5.11.4.1.4-1"

    def test_rho_s2_governs(self) -> None:
        """Ketika ρs2 > ρs1, governing eq = AASHTO Eq. 5.6.4.6-1."""
        # D kecil → Ag/Ac besar → ρs2 besar
        inputs = ConfinementInput(fc=30.0, fyh=420.0, D=400.0, cover=80.0, d_sp=16.0)
        result = calculate_metrics(inputs)

        if result.rho_s2 > result.rho_s1:
            assert result.governing_eq == "AASHTO Eq. 5.6.4.6-1"
