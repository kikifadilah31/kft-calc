"""
Unit tests untuk modul punching shear pilecap.

Data verifikasi diambil dari:
    references/reference_for_pilecap_punching_shear/Punching Shear Pilecap.cpd

Data CalcPad (CORNER pile):
    P_u = 12100 kN, fc = 35 MPa, D = 1800 mm
    b_1 = 1800 mm, b_2 = 1800 mm, t = 3000 mm, cover = 50 mm

Dari CalcPad:
    A = 0.25 * pi * 1800^2 = 2544690.05 mm2
    c_1 = c_2 = sqrt(A) = 1595.21 mm
    d_v = 3000 - 50 = 2950 mm
    a_1 = c_1/2 + b_1 = 797.6 + 1800 = 2597.6 mm (di CalcPad)
    a_2 = c_2/2 + b_2 = 797.6 + 1800 = 2597.6 mm (di CalcPad)
    b_o = a_1 + c_1 + d_v + a_2 + c_2  (CORNER)
        = 2597.6 + 1595.2 + 2950 + 2597.6 + 1595.2 = 11335.6 mm
    beta_c = 1.0
    V_n1 = (0.17 + 0.33/1.0) * sqrt(35) * 11335.6 * 2950
           = 0.5 * 5.9161 * 11335.6 * 2950
           = 0.5 * 5.9161 * 33439960
           ≈ 98928 kN (perlu dihitung tepat)
    V_n_max = 0.33 * sqrt(35) * 11335.6 * 2950
    V_n = min(V_n1, V_n_max)
    V_r = 0.75 * V_n
"""

import math

import pytest
from pydantic import ValidationError

from kft_calc.modules.punching_shear.core import (
    PilePosition,
    PunchingShearInput,
    PunchingShearOutput,
    calculate_punching_shear,
)

# ── Data dari CalcPad ──
# a_1 = a_2 = c/2 + b = 1595.21/2 + 1800 ≈ 2597.6 mm
CALCPAD_A1 = math.sqrt(0.25 * math.pi * 1800**2) / 2 + 1800
CALCPAD_A2 = CALCPAD_A1


@pytest.fixture
def calcpad_input():
    """Input sesuai data dari Punching Shear Pilecap.cpd."""
    return PunchingShearInput(
        P_u=12100,
        fc=35,
        D=1800,
        t=3000,
        cover=50,
        a_1=CALCPAD_A1,
        a_2=CALCPAD_A2,
        pile_position=PilePosition.CORNER,
    )


@pytest.fixture
def calcpad_result(calcpad_input):
    """Output dari data CalcPad."""
    return calculate_punching_shear(calcpad_input)


# ═══════════════════════════════════════════════════════════════════════════
# HAPPY PATH — Verifikasi dengan data CalcPad
# ═══════════════════════════════════════════════════════════════════════════


class TestHappyPath:
    """Verifikasi perhitungan dengan data dari CalcPad."""

    def test_pile_area(self, calcpad_result):
        """A = 0.25 * pi * D^2."""
        expected_A = 0.25 * math.pi * 1800**2
        assert abs(calcpad_result.A - expected_A) < 1

    def test_equivalent_width(self, calcpad_result):
        """c_1 = c_2 = sqrt(A) untuk tiang bundar."""
        expected_c = math.sqrt(0.25 * math.pi * 1800**2)
        assert abs(calcpad_result.c_1 - expected_c) < 1
        assert abs(calcpad_result.c_2 - expected_c) < 1

    def test_effective_depth(self, calcpad_result):
        """d_v = t - cover."""
        assert calcpad_result.d_v == pytest.approx(2950.0, abs=0.1)

    def test_beta_c_circular(self, calcpad_result):
        """beta_c = 1.0 untuk tiang bundar (c_1 == c_2)."""
        assert calcpad_result.beta_c == pytest.approx(1.0, abs=0.01)

    def test_b_o_corner(self, calcpad_result):
        """b_o CORNER = a_1 + c_1 + d_v + a_2 + c_2."""
        c = math.sqrt(0.25 * math.pi * 1800**2)
        d_v = 2950
        expected_bo = CALCPAD_A1 + c + d_v + CALCPAD_A2 + c
        assert calcpad_result.b_o == pytest.approx(expected_bo, rel=0.01)

    def test_V_n1_formula(self, calcpad_result):
        """V_n1 = (0.17 + 0.33/beta_c) * sqrt(fc) * b_o * d_v / 1000."""
        fc = 35
        b_o = calcpad_result.b_o
        d_v = calcpad_result.d_v
        beta_c = calcpad_result.beta_c
        expected = (0.17 + 0.33 / beta_c) * math.sqrt(fc) * b_o * d_v / 1000
        assert calcpad_result.V_n1 == pytest.approx(expected, rel=0.01)

    def test_V_n_max_formula(self, calcpad_result):
        """V_n_max = 0.33 * sqrt(fc) * b_o * d_v / 1000."""
        fc = 35
        b_o = calcpad_result.b_o
        d_v = calcpad_result.d_v
        expected = 0.33 * math.sqrt(fc) * b_o * d_v / 1000
        assert calcpad_result.V_n_max == pytest.approx(expected, rel=0.01)

    def test_V_n_governing(self, calcpad_result):
        """V_n = min(V_n1, V_n_max)."""
        assert calcpad_result.V_n == pytest.approx(
            min(calcpad_result.V_n1, calcpad_result.V_n_max), rel=0.01
        )

    def test_V_r_capacity(self, calcpad_result):
        """V_r = phi_V * V_n."""
        assert calcpad_result.V_r == pytest.approx(0.75 * calcpad_result.V_n, rel=0.01)

    def test_status_ok(self, calcpad_result):
        """Dengan data CalcPad, V_r harus > P_u → OK."""
        assert calcpad_result.status == "OK"
        assert calcpad_result.V_r >= 12100

    def test_output_is_pydantic_model(self, calcpad_result):
        """Output harus instance PunchingShearOutput."""
        assert isinstance(calcpad_result, PunchingShearOutput)

    def test_phi_V_is_075(self, calcpad_result):
        """Reduction factor selalu 0.75."""
        assert calcpad_result.phi_V == 0.75


# ═══════════════════════════════════════════════════════════════════════════
# NOT OK — Kapasitas tidak cukup
# ═══════════════════════════════════════════════════════════════════════════


class TestNotOk:
    """Kasus di mana kapasitas tidak mencukupi."""

    def test_high_load_not_ok(self):
        """P_u sangat besar → NOT OK."""
        inputs = PunchingShearInput(
            P_u=999999,
            fc=25,
            D=600,
            t=800,
            cover=50,
            a_1=500,
            a_2=500,
            pile_position=PilePosition.CORNER,
        )
        result = calculate_punching_shear(inputs)
        assert result.status == "NOT OK"
        assert result.utilization_ratio > 1.0


# ═══════════════════════════════════════════════════════════════════════════
# INPUT VALIDATION
# ═══════════════════════════════════════════════════════════════════════════


class TestInputValidation:
    """Validasi input Pydantic."""

    def test_P_u_negative_raises(self):
        with pytest.raises(ValidationError):
            PunchingShearInput(
                P_u=-100,
                fc=35,
                D=1800,
                t=3000,
                a_1=2000,
                a_2=2000,
            )

    def test_fc_zero_raises(self):
        with pytest.raises(ValidationError):
            PunchingShearInput(
                P_u=1000,
                fc=0,
                D=1800,
                t=3000,
                a_1=2000,
                a_2=2000,
            )

    def test_cover_exceeds_thickness_raises(self):
        with pytest.raises(ValidationError):
            PunchingShearInput(
                P_u=1000,
                fc=35,
                D=1800,
                t=100,
                cover=150,
                a_1=2000,
                a_2=2000,
            )

    def test_D_negative_raises(self):
        with pytest.raises(ValidationError):
            PunchingShearInput(
                P_u=1000,
                fc=35,
                D=-500,
                t=3000,
                a_1=2000,
                a_2=2000,
            )

    def test_a1_negative_raises(self):
        with pytest.raises(ValidationError):
            PunchingShearInput(
                P_u=1000,
                fc=35,
                D=1800,
                t=3000,
                a_1=-100,
                a_2=2000,
            )


# ═══════════════════════════════════════════════════════════════════════════
# PILE POSITIONS — b_o berbeda
# ═══════════════════════════════════════════════════════════════════════════


class TestPilePositions:
    """Verifikasi b_o berbeda untuk setiap posisi tiang."""

    def _make_input(self, position):
        return PunchingShearInput(
            P_u=5000,
            fc=35,
            D=1000,
            t=2000,
            cover=50,
            a_1=1500,
            a_2=1500,
            pile_position=position,
        )

    def test_inner_has_largest_bo(self):
        """Inner pile harus punya b_o terbesar (full perimeter)."""
        corner = calculate_punching_shear(self._make_input(PilePosition.CORNER))
        inner = calculate_punching_shear(self._make_input(PilePosition.INNER))
        assert inner.b_o > corner.b_o

    def test_edge_between_corner_and_inner(self):
        """Edge b_o harus antara corner dan inner."""
        corner = calculate_punching_shear(self._make_input(PilePosition.CORNER))
        edge = calculate_punching_shear(self._make_input(PilePosition.EDGE))
        inner = calculate_punching_shear(self._make_input(PilePosition.INNER))
        assert corner.b_o < edge.b_o < inner.b_o

    def test_larger_bo_means_larger_capacity(self):
        """b_o lebih besar → V_r lebih besar."""
        corner = calculate_punching_shear(self._make_input(PilePosition.CORNER))
        inner = calculate_punching_shear(self._make_input(PilePosition.INNER))
        assert inner.V_r > corner.V_r


# ═══════════════════════════════════════════════════════════════════════════
# b_o OVERRIDE
# ═══════════════════════════════════════════════════════════════════════════


class TestBoOverride:
    """Verifikasi fitur b_o override."""

    def test_override_uses_custom_value(self):
        """Jika b_o_override diisi, gunakan nilai tersebut."""
        inputs = PunchingShearInput(
            P_u=5000,
            fc=35,
            D=1000,
            t=2000,
            cover=50,
            a_1=1500,
            a_2=1500,
            pile_position=PilePosition.CORNER,
            b_o_override=9999.0,
        )
        result = calculate_punching_shear(inputs)
        assert result.b_o == pytest.approx(9999.0, abs=0.1)
        assert result.b_o_is_override is True

    def test_no_override_uses_calculated(self):
        """Tanpa override, b_o dihitung otomatis."""
        inputs = PunchingShearInput(
            P_u=5000,
            fc=35,
            D=1000,
            t=2000,
            cover=50,
            a_1=1500,
            a_2=1500,
            pile_position=PilePosition.CORNER,
        )
        result = calculate_punching_shear(inputs)
        assert result.b_o_is_override is False
