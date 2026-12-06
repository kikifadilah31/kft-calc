"""
Unit tests untuk modul kapasitas penampang box girder.

Data verifikasi diambil dari:
    references/reference_for_box_girder/main.typ (blok DATA CONTOH)

Nilai acuan (expected) diperoleh dengan meng-compile main.typ panduan dan
membaca nilai variabelnya lewat `typst query` (presisi penuh), yaitu:
    Contoh A  — tengah bentang, momen positif (Bab 4.8)
    Contoh B  — muka pilar, momen negatif (Bab 4.8)
    Contoh C  — kompatibilitas regangan Penampang A dan B (Bab 4.8)
    Penampang C — geser non-segmental & segmental (Bab 5.10),
                  geser + torsi (Bab 6.6)

Tulangan pasif A_s selalu diperhitungkan pada lentur. Panduan asli
mengabaikan A_s pelat atas pada Contoh B/C, sehingga acuan B dan C diambil
dari salinan main.typ yang dimodifikasi agar A_s ikut (Pers. 5.6.3.1.1-3/-4,
5.6.3.2.2-1 dengan suku A_s, dan d_e menurut 5.7.2.8-2).
"""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from kft_calc.modules.box_girder.core import (
    BoxGirderInput,
    MomentSign,
    SegmentType,
    ShearProcedure,
    calculate_box_girder,
)

REL = 1e-3  # Toleransi relatif (output dibulatkan)

# ── Data umum (blok DATA CONTOH panduan) ──
BASE = dict(
    fc=50.0,
    fpe=1100.0,
    fy=420.0,
    h=2500.0,
    b_top=11000.0,
    t_top=300.0,
    t_web=450.0,
    b_bot=6000.0,
    d_duct=100.0,
    A_strand=140.0,
    d_stirrup=19.0,
    s=150.0,
    D_slab_bar=25.0,  # Mode cek: tata letak A_s contoh panduan memenuhi resume
)

# Penampang A: tengah bentang, M_u Kuat I = 42 150 kN.m
SECTION_A = dict(
    t_bot=250.0, n_strands=76, y_ps=150.0, A_s=15000.0, d_s=2425.0,
    M_u=42150.0, V_u=0.0, moment_sign=MomentSign.POSITIVE,
)
# Penampang B/C: muka pilar, momen negatif
SECTION_B = dict(
    t_bot=500.0, n_strands=228, y_ps=175.0, A_s=20000.0, d_s=2440.0,
    moment_sign=MomentSign.NEGATIVE,
)


def _inp(**kw) -> BoxGirderInput:
    return BoxGirderInput(**{**BASE, **kw})


@pytest.fixture
def res_a():
    return calculate_box_girder(_inp(**SECTION_A))


@pytest.fixture
def res_b():
    return calculate_box_girder(_inp(**SECTION_B, M_u=105250.0, V_u=0.0))


@pytest.fixture
def res_c_shear():
    """Penampang C tanpa torsi (Bab 5.10, prosedur 5.7.3)."""
    return calculate_box_girder(
        _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=0.0)
    )


@pytest.fixture
def res_c_torsion():
    """Penampang C dengan torsi (Bab 6.6, prosedur 5.7.3)."""
    return calculate_box_girder(
        _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=8000.0)
    )


def _segmental(**kw):
    return calculate_box_girder(
        _inp(
            **SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0,
            segment_type=SegmentType.SEGMENTAL_CIP,
            shear_procedure=ShearProcedure.SEGMENTAL, **kw,
        )
    )


# ─── HAPPY PATH: LENTUR ─────────────────────────────────────────────────────


class TestFlexureSectionA:
    """Contoh A — momen positif, perilaku persegi, A_s ikut."""

    def test_material(self, res_a):
        assert res_a.material.alpha1 == pytest.approx(0.85)
        assert res_a.material.beta1 == pytest.approx(0.692857, rel=REL)
        assert res_a.material.k == pytest.approx(0.28)
        assert res_a.material.fr == pytest.approx(4.454773, rel=REL)

    def test_section_props(self, res_a):
        assert res_a.section.A_g == pytest.approx(6555000.0)
        assert res_a.section.y_t == pytest.approx(960.354691, rel=REL)
        assert res_a.section.I_g == pytest.approx(5931284675343.25, rel=REL)

    def test_neutral_axis_and_fps(self, res_a):
        f = res_a.flexure
        assert f.is_rectangular
        assert f.c == pytest.approx(79.965986, rel=REL)
        assert f.a == pytest.approx(55.405005, rel=REL)
        assert f.fps == pytest.approx(1842.278176, rel=REL)

    def test_moment_capacity(self, res_a):
        f = res_a.flexure
        assert f.M_n == pytest.approx(60624.277739, rel=REL)
        assert f.phi == pytest.approx(1.0)
        assert f.M_r == pytest.approx(60624.277739, rel=REL)

    def test_min_reinforcement(self, res_a):
        mr = res_a.min_reinf
        assert mr.fcpe == pytest.approx(6.007429, rel=REL)
        assert mr.M_cr == pytest.approx(52915.427572, rel=REL)
        assert mr.M_min == pytest.approx(52915.427572, rel=REL)

    def test_strain_compatibility(self, res_a):
        sc = res_a.strain_compat
        assert sc is not None
        assert sc.eps_de == pytest.approx(0.000157165, rel=REL)
        assert sc.c == pytest.approx(80.447426, rel=REL)
        assert sc.n_iter == 17
        assert sc.M_n == pytest.approx(60975.957094, rel=REL)
        assert sc.M_r == pytest.approx(60975.957094, rel=REL)

    def test_status_ok(self, res_a):
        assert res_a.flexure_governing == "approx"
        assert res_a.status == "OK"


class TestFlexureSectionB:
    """Contoh B — momen negatif, A_s pelat atas ikut diperhitungkan."""

    def test_section_props(self, res_b):
        assert res_b.section.A_g == pytest.approx(7830000.0)
        assert res_b.section.y_t == pytest.approx(1150.0)
        assert res_b.section.I_g == pytest.approx(7385725000000.0, rel=REL)

    def test_flexure(self, res_b):
        f = res_b.flexure
        assert f.As_used == pytest.approx(20000.0)
        assert f.is_rectangular
        assert f.c == pytest.approx(368.665056, rel=REL)
        assert f.a == pytest.approx(255.432217, rel=REL)
        assert f.fps == pytest.approx(1777.419028, rel=REL)
        assert f.M_n == pytest.approx(144086.559475, rel=REL)
        assert f.M_r == pytest.approx(144086.559475, rel=REL)

    def test_min_reinforcement(self, res_b):
        assert res_b.min_reinf.fcpe == pytest.approx(9.814754, rel=REL)
        assert res_b.min_reinf.M_cr == pytest.approx(115113.687564, rel=REL)

    def test_strain_compatibility_includes_As(self, res_b):
        sc = res_b.strain_compat
        assert sc is not None
        assert len(sc.layers) == 2
        assert sc.eps_de == pytest.approx(0.000252863, rel=REL)
        assert sc.c == pytest.approx(380.105499, rel=REL)
        assert sc.n_iter == 15
        assert sc.M_n == pytest.approx(148247.099776, rel=REL)


# ─── HAPPY PATH: GESER ──────────────────────────────────────────────────────


class TestShearGeneral:
    """Penampang C tanpa torsi, Prosedur Umum 5.7.3 per web."""

    def test_parameters(self, res_c_shear):
        g = res_c_shear.shear_general
        assert g is not None
        assert g.d_e == pytest.approx(2340.0, abs=1.0)
        assert g.d_v == pytest.approx(2212.114579, rel=REL)
        assert g.lambda_duct == pytest.approx(0.901235, rel=REL)
        assert g.eps_s == pytest.approx(0.000424264, rel=REL)
        assert g.theta == pytest.approx(30.484925, rel=REL)
        assert g.beta == pytest.approx(3.641334, rel=REL)

    def test_resistance(self, res_c_shear):
        g = res_c_shear.shear_general
        assert g.V_c == pytest.approx(2127.373502, rel=REL)
        assert g.Av_s_req == pytest.approx(1.492334, rel=REL)
        assert g.Av_s_prov == pytest.approx(3.780383, rel=REL)
        assert g.V_s == pytest.approx(5377.041841, rel=REL)
        assert g.V_n == pytest.approx(8254.415343, rel=REL)

    def test_spacing_and_minimum(self, res_c_shear):
        g = res_c_shear.shear_general
        assert g.v_u == pytest.approx(4.269419, rel=REL)
        assert g.s_max == pytest.approx(600.0)
        assert g.Av_s_min == pytest.approx(0.628820, rel=REL)

    def test_torsion_not_required(self, res_c_shear):
        assert not res_c_shear.torsion.required
        assert res_c_shear.status == "OK"


class TestShearSegmental:
    """Penampang C, prosedur segmental 5.12.5.3.8 (seluruh box)."""

    def test_resistance(self):
        s = _segmental().shear_segmental
        assert s is not None
        assert s.d == pytest.approx(2325.0)
        assert s.f_pc == pytest.approx(4.484291, rel=REL)
        assert s.K == pytest.approx(2.0)
        assert s.V_c == pytest.approx(4912.341520, rel=REL)
        assert s.Av_s_req == pytest.approx(3.503320, rel=REL)
        assert s.V_s == pytest.approx(7383.088311, rel=REL)
        assert s.V_n == pytest.approx(12295.429831, rel=REL)
        assert s.v_u == pytest.approx(3.982477, rel=REL)
        assert s.Av_s_min == pytest.approx(1.257640, rel=REL)


# ─── HAPPY PATH: TORSI ──────────────────────────────────────────────────────


class TestTorsionGeneral:
    """Penampang C dengan T_u = 8000 kN.m, Prosedur Umum."""

    def test_geometry(self, res_c_torsion):
        t = res_c_torsion.torsion
        assert t.A_o == pytest.approx(11655000.0)
        assert t.p_h == pytest.approx(15300.0)
        assert t.b_e == pytest.approx(250.0)
        assert t.A_cp == pytest.approx(16500000.0)
        assert t.p_c == pytest.approx(27000.0)
        assert t.be_ok

    def test_cracking_and_requirement(self, res_c_torsion):
        t = res_c_torsion.torsion
        assert t.K == pytest.approx(1.709310, rel=REL)
        assert t.T_cr == pytest.approx(23243.529956, rel=REL)
        assert t.T_lim == pytest.approx(5229.794240, rel=REL)
        assert t.required

    def test_veff_used_in_eps_s(self, res_c_torsion):
        g = res_c_torsion.shear_general
        assert res_c_torsion.torsion.V_eff == pytest.approx(5337.408837, rel=REL)
        assert g.eps_s == pytest.approx(0.000587054, rel=REL)
        assert g.theta == pytest.approx(31.054688, rel=REL)
        assert g.V_c == pytest.approx(1947.037928, rel=REL)

    def test_transverse(self, res_c_torsion):
        t = res_c_torsion.torsion
        assert t.Av_s_shear == pytest.approx(1.656168, rel=REL)
        assert t.At_s_req == pytest.approx(0.606639, rel=REL)
        assert t.leg_req == pytest.approx(1.434723, rel=REL)
        assert t.leg_prov == pytest.approx(1.890192, rel=REL)
        assert t.s_max == pytest.approx(300.0)
        assert t.V_s_web == pytest.approx(3569.654507, rel=REL)
        assert t.V_n_web == pytest.approx(6266.692435, rel=REL)

    def test_longitudinal(self, res_c_torsion):
        lg = res_c_torsion.longitudinal
        assert lg is not None
        assert lg.V_s_total == pytest.approx(7139.309014, rel=REL)
        assert lg.demand == pytest.approx(46612.533042, rel=REL)
        assert lg.capacity == pytest.approx(65135.215359, rel=REL)
        assert res_c_torsion.torsion.A_l == pytest.approx(13891.442463, rel=REL)

    def test_status(self, res_c_torsion):
        assert res_c_torsion.status == "OK"


class TestTorsionSegmental:
    def test_segmental_torsion(self):
        t = _segmental(T_u=8000.0).torsion
        assert t.stress_combo == pytest.approx(4.957031, rel=REL)
        assert t.stress_limit == pytest.approx(1.25 * 50**0.5, rel=REL)
        assert t.At_s_req == pytest.approx(0.907937, rel=REL)
        assert t.leg_req == pytest.approx(1.783767, rel=REL)
        assert t.A_l == pytest.approx(13891.442463, rel=REL)


# ─── EDGE CASE: NOT OK ──────────────────────────────────────────────────────


class TestNotOk:
    def test_flexure_not_ok(self):
        r = calculate_box_girder(_inp(**{**SECTION_A, "M_u": 70000.0}))
        flex = next(c for c in r.checks if c.clause == "5.6.3.2.1-1")
        assert flex.status == "NOT OK"
        assert r.status == "NOT OK"

    def test_shear_not_ok(self):
        r = calculate_box_girder(
            _inp(**SECTION_B, M_u=85000.0, V_u=20000.0, V_p=1500.0)
        )
        shear = next(c for c in r.checks if c.clause == "5.7.3.3-1")
        assert shear.status == "NOT OK"
        assert r.status == "NOT OK"

    def test_spacing_not_ok_with_torsion(self):
        r = calculate_box_girder(
            _inp(**{**SECTION_B, "s": 350.0}, M_u=85000.0, V_u=9000.0,
                 V_p=1500.0, T_u=8000.0)
        )
        assert r.status == "NOT OK"


# ─── VALIDASI INPUT ─────────────────────────────────────────────────────────


class TestInputValidation:
    def test_fpe_below_half_fpu(self):
        with pytest.raises(ValidationError, match="0.5 f_pu"):
            _inp(**{**SECTION_A}, fpe=900.0)

    def test_multi_cell_rejected(self):
        with pytest.raises(ValidationError, match="n_webs = 2"):
            _inp(**SECTION_A, n_webs=3)

    def test_torsion_high_strength_rejected(self):
        with pytest.raises(ValidationError, match="69"):
            _inp(**{**BASE, **SECTION_A, "fc": 80.0, "T_u": 100.0})

    def test_segmental_procedure_on_non_segmental(self):
        with pytest.raises(ValidationError, match="segmental"):
            _inp(**SECTION_A, shear_procedure=ShearProcedure.SEGMENTAL)

    def test_slabs_thicker_than_h(self):
        with pytest.raises(ValidationError):
            _inp(**{**SECTION_A, "t_bot": 2300.0})

    def test_fy_above_420(self):
        with pytest.raises(ValidationError):
            _inp(**{**BASE, **SECTION_A, "fy": 500.0})

    def test_duct_larger_than_web(self):
        with pytest.raises(ValidationError):
            _inp(**{**BASE, **SECTION_A, "d_duct": 450.0})

    def test_negative_moment_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**{**SECTION_A, "M_u": -1.0})


# ─── INPUT EKSTREM & CABANG ─────────────────────────────────────────────────


class TestBranches:
    def test_fpu_not_1860_skips_strain_compat(self):
        r = calculate_box_girder(
            _inp(**SECTION_A, fpu=1725.0, fpe=1000.0)
        )
        assert r.strain_compat is None
        assert r.strain_compat_note is not None

    def test_flanged_behavior(self):
        r = calculate_box_girder(
            _inp(**{**SECTION_A, "t_top": 150.0, "n_strands": 300})
        )
        assert not r.flexure.is_rectangular

    def test_ungrouted_duct(self):
        r = calculate_box_girder(
            _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0,
                 duct_grouted=False)
        )
        g = r.shear_general
        assert g.b_v == pytest.approx(350.0)
        assert g.lambda_duct == pytest.approx(1.0)

    def test_minimum_valid(self):
        r = calculate_box_girder(
            BoxGirderInput(
                fc=30.0, fpe=1000.0, fy=280.0, h=1200.0, b_top=6000.0,
                t_top=200.0, t_web=300.0, b_bot=3000.0, t_bot=150.0,
                n_strands=12, y_ps=100.0, d_s=1150.0, d_stirrup=13.0,
                s=200.0, M_u=1.0, V_u=1.0,
            )
        )
        assert r.status == "OK"

    def test_maximum_valid(self):
        r = calculate_box_girder(
            _inp(**{**SECTION_B, "fc": 69.0}, M_u=85000.0, V_u=9000.0,
                 V_p=1500.0, T_u=8000.0)
        )
        assert r.material.alpha1 == pytest.approx(0.85)
        assert r.status in ("OK", "NOT OK")

    def test_alpha1_high_strength(self):
        r = calculate_box_girder(_inp(**{**SECTION_A, "fc": 90.0}))
        assert r.material.alpha1 == pytest.approx(
            0.85 - 0.02 * (90 - 69) / 6.9, rel=REL
        )
        assert r.material.beta1 == pytest.approx(0.65)

    def test_precast_segmental_gamma1(self):
        r = calculate_box_girder(
            _inp(**SECTION_A, segment_type=SegmentType.SEGMENTAL_PRECAST)
        )
        assert r.min_reinf.gamma1 == pytest.approx(1.2)


# ─── PROPERTY-BASED ─────────────────────────────────────────────────────────


@settings(max_examples=40, deadline=None)
@given(
    M_u=st.floats(min_value=0.0, max_value=150000.0),
    V_u=st.floats(min_value=0.0, max_value=20000.0),
    T_u=st.floats(min_value=0.0, max_value=15000.0),
    s=st.floats(min_value=75.0, max_value=400.0),
)
def test_status_always_valid(M_u, V_u, T_u, s):
    r = calculate_box_girder(
        _inp(**{**SECTION_B, "s": s}, M_u=M_u, V_u=V_u, V_p=0.0, T_u=T_u)
    )
    assert r.status in ("OK", "NOT OK")
    assert r.flexure.M_r > 0
    assert r.shear_general is not None and r.shear_general.V_n > 0


# ─── INPUT MANUAL GEOMETRI TORSI ────────────────────────────────────────────


def _torsion_case(**kw):
    return calculate_box_girder(
        _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=8000.0, **kw)
    )


class TestTorsionOverride:
    def test_override_equal_to_geometry_gives_same_result(self, res_c_torsion):
        r = _torsion_case(
            A_o_override=11655000.0, p_h_override=15300.0,
            A_cp_override=16500000.0, p_c_override=27000.0, b_e_override=250.0,
        )
        assert r.torsion.T_cr == pytest.approx(res_c_torsion.torsion.T_cr)
        assert r.torsion.A_l == pytest.approx(res_c_torsion.torsion.A_l)
        assert r.torsion.A_o_is_override and r.torsion.b_e_is_override
        assert not res_c_torsion.torsion.A_o_is_override

    def test_override_changes_results(self, res_c_torsion):
        r = _torsion_case(A_o_override=10000000.0, b_e_override=200.0)
        t = r.torsion
        assert t.A_o == pytest.approx(10000000.0)
        assert t.A_o_geo == pytest.approx(11655000.0)
        # T_cr = 0.33 K lambda sqrt(f'c) 2 A_o b_e
        expected = 0.33 * t.K * 50**0.5 * 2 * 10000000.0 * 200.0 / 1e6
        assert t.T_cr == pytest.approx(expected, rel=REL)
        # A_l = (T_u/phi) p_h / (2 A_o f_y)
        assert t.A_l == pytest.approx(
            (8000 / 0.9) * 1e6 * 15300 / (2 * 10000000.0 * 420), rel=REL
        )

    def test_be_limit_uses_overridden_acp_pc(self):
        r = _torsion_case(A_cp_override=6000000.0, p_c_override=30000.0)
        assert r.torsion.be_limit == pytest.approx(200.0)
        assert not r.torsion.be_ok
        assert any(c.clause == "C5.7.2.1" for c in r.checks)


# ─── PROPORSI TULANGAN ──────────────────────────────────────────────────────


class TestRebarDistribution:
    def test_default_geometric_ratios(self, res_c_torsion):
        rb = res_c_torsion.rebar
        assert not rb.Al_ratios_manual
        assert rb.A_l_top == pytest.approx(5039, abs=1)
        assert rb.A_l_bot == pytest.approx(5039, abs=1)
        assert rb.A_l_web_left == pytest.approx(1907, abs=1)
        assert rb.A_l_web_right == pytest.approx(1907, abs=1)
        total = rb.A_l_top + rb.A_l_bot + rb.A_l_web_left + rb.A_l_web_right
        assert total == pytest.approx(res_c_torsion.torsion.A_l, abs=2)

    def test_manual_ratios(self, res_c_torsion):
        r = _torsion_case(
            Al_ratio_top=0.4, Al_ratio_bot=0.3,
            Al_ratio_web_left=0.2, Al_ratio_web_right=0.1,
        )
        rb, Al = r.rebar, r.torsion.A_l
        assert rb.Al_ratios_manual
        assert rb.A_l_top == pytest.approx(0.4 * Al, abs=1)
        assert rb.A_l_web_right == pytest.approx(0.1 * Al, abs=1)

    def test_ratios_must_sum_to_one(self):
        with pytest.raises(ValidationError, match="1.0"):
            _inp(**SECTION_B, M_u=1.0, V_u=1.0, Al_ratio_top=0.5,
                 Al_ratio_bot=0.5, Al_ratio_web_left=0.5, Al_ratio_web_right=0.5)

    def test_ratios_all_or_nothing(self):
        with pytest.raises(ValidationError, match="keempat"):
            _inp(**SECTION_B, M_u=1.0, V_u=1.0, Al_ratio_top=0.5)

    def test_cantilever_split_negative_moment(self, res_c_torsion):
        rb = res_c_torsion.rebar
        assert rb.tension_slab == "top"
        assert rb.ratio_cantilever == pytest.approx(5000 / 11000, rel=REL)
        assert rb.A_s_cantilever + rb.A_s_cell == pytest.approx(20000, abs=1)
        assert rb.A_s_tension_total == pytest.approx(rb.A_s_cell + rb.A_l_top, abs=1)

    def test_cantilever_split_manual_does_not_change_capacity(self, res_c_torsion):
        r = _torsion_case(As_ratio_cantilever=0.25)
        assert r.rebar.A_s_cantilever == pytest.approx(5000, abs=1)
        assert r.flexure.M_r == pytest.approx(res_c_torsion.flexure.M_r)
        assert r.longitudinal.capacity == pytest.approx(
            res_c_torsion.longitudinal.capacity
        )

    def test_positive_moment_no_cantilever(self, res_a):
        rb = res_a.rebar
        assert rb.tension_slab == "bot"
        assert rb.A_s_cantilever == 0
        assert rb.A_l_top is None  # torsi diabaikan


# ─── GAMBAR DINAMIS ─────────────────────────────────────────────────────────


class TestFigures:
    @pytest.mark.parametrize(
        "case",
        ["a", "c_torsion", "segmental", "override"],
    )
    def test_svgs_are_valid_and_typst_safe(self, case, res_a, res_c_torsion):
        import xml.etree.ElementTree as ET

        from kft_calc.modules.box_girder.figures import build_figures

        if case == "a":
            inp, res = _inp(**SECTION_A), res_a
        elif case == "c_torsion":
            inp = _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0,
                       T_u=8000.0)
            res = res_c_torsion
        elif case == "segmental":
            inp = _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0,
                       T_u=8000.0, segment_type=SegmentType.SEGMENTAL_CIP,
                       shear_procedure=ShearProcedure.SEGMENTAL)
            res = calculate_box_girder(inp)
        else:
            inp = _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0,
                       T_u=8000.0, A_o_override=10000000.0,
                       Al_ratio_top=0.4, Al_ratio_bot=0.3,
                       Al_ratio_web_left=0.2, Al_ratio_web_right=0.1)
            res = calculate_box_girder(inp)
        figs = build_figures(inp, res)
        assert set(figs) == {"section", "flexure", "strain", "shear", "torsion",
                             "rebar"}
        for svg in figs.values():
            if not svg:  # strain kosong bila kompatibilitas regangan tidak berlaku
                continue
            ET.fromstring(svg)
            assert '"' not in svg and "\\" not in svg and "\n" not in svg
        assert "b<tspan" in figs["section"]  # label b_atas
        assert "c = " in figs["flexure"]
        assert "θ = " in figs["shear"]
        assert "A<tspan" in figs["torsion"]
        if res.strain_compat is not None:
            assert "= 0.003" in figs["strain"] and "C = " in figs["strain"]
        if case == "override":
            assert "input manual" in figs["torsion"]
            assert "proporsi manual" in figs["torsion"]


# ─── INPUT MANUAL PROPERTI PENAMPANG ────────────────────────────────────────


class TestSectionOverride:
    def test_equal_to_geometry_gives_same_result(self, res_b):
        r = calculate_box_girder(_inp(
            **SECTION_B, M_u=105250.0, V_u=0.0, A_g_override=7830000.0,
            I_g_override=7385725000000.0, y_t_override=1150.0,
        ))
        assert r.min_reinf.M_cr == pytest.approx(res_b.min_reinf.M_cr)
        assert r.section.A_g_is_override and r.section.y_t_is_override
        assert not res_b.section.A_g_is_override

    def test_override_changes_cracking_moment(self):
        Ag, Ig, yt = 8000000.0, 8.0e12, 1100.0
        r = calculate_box_girder(_inp(
            **SECTION_B, M_u=105250.0, V_u=0.0,
            A_g_override=Ag, I_g_override=Ig, y_t_override=yt,
        ))
        sec = r.section
        assert sec.y_b == pytest.approx(2500.0 - yt)
        assert sec.A_g_geo == pytest.approx(7830000.0)
        # Momen negatif: serat tarik = atas, e = y_t - y_ps
        P = 228 * 140.0 * 1100.0
        e = yt - 175.0
        fcpe = P / Ag + P * e * yt / Ig
        Mcr = (1.6 * 0.63 * 50**0.5 + 1.1 * fcpe) * Ig / yt / 1e6
        assert r.min_reinf.fcpe == pytest.approx(fcpe, rel=REL)
        assert r.min_reinf.M_cr == pytest.approx(Mcr, rel=REL)
        assert r.torsion.f_pc == pytest.approx(P / Ag, rel=REL)

    def test_yt_must_be_less_than_h(self):
        with pytest.raises(ValidationError, match="y_t"):
            _inp(**SECTION_B, M_u=1.0, V_u=1.0, y_t_override=2500.0)


# ─── FAKTOR TAHANAN SEBAGAI INPUT ───────────────────────────────────────────


class TestResistanceFactors:
    def test_flexure_phi_capped_by_input_max(self, res_a):
        r = calculate_box_girder(_inp(**SECTION_A, phi_flexure_max=0.90))
        assert r.flexure.phi == pytest.approx(0.90)
        assert r.flexure.M_r == pytest.approx(0.90 * res_a.flexure.M_n, rel=REL)
        assert r.strain_compat.phi == pytest.approx(0.90)

    def test_phi_v_used_in_shear_and_torsion(self, res_c_torsion):
        r = calculate_box_girder(_inp(
            **SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=8000.0,
            phi_v=0.85,
        ))
        g, t = r.shear_general, r.torsion
        assert g.phi_V_n == pytest.approx(0.85 * g.V_n, rel=REL)
        assert t.T_lim == pytest.approx(0.25 * 0.85 * t.T_cr, rel=REL)
        assert t.A_l == pytest.approx(res_c_torsion.torsion.A_l * 0.90 / 0.85,
                                      rel=REL)

    def test_phi_c_used_in_longitudinal_check(self):
        kw = dict(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, N_u=1000.0)
        r1 = calculate_box_girder(_inp(**kw, phi_c=0.75))
        r2 = calculate_box_girder(_inp(**kw, phi_c=0.50))
        diff = r2.longitudinal.demand - r1.longitudinal.demand
        assert diff == pytest.approx(0.5 * 1000.0 * (1 / 0.50 - 1 / 0.75),
                                     abs=0.5)

    def test_phi_flexure_max_below_075_rejected(self):
        with pytest.raises(ValidationError, match="0.75"):
            _inp(**SECTION_A, phi_flexure_max=0.70)


# ─── INPUT MANUAL f_cpe DARI MODEL ──────────────────────────────────────────


class TestFcpeOverride:
    def test_fcpe_override_used_in_cracking_moment(self, res_b):
        r = calculate_box_girder(_inp(
            **SECTION_B, M_u=105250.0, V_u=0.0, f_cpe_override=12.0,
        ))
        mr = r.min_reinf
        assert mr.fcpe_is_override and not res_b.min_reinf.fcpe_is_override
        assert mr.fcpe == pytest.approx(12.0)
        assert mr.fcpe_geo == pytest.approx(res_b.min_reinf.fcpe, rel=REL)
        S = res_b.section.S_tension
        expected = (1.6 * 0.63 * 50**0.5 + 1.1 * 12.0) * S / 1e6
        assert mr.M_cr == pytest.approx(expected, rel=REL)

    def test_fcpe_override_negative_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**SECTION_B, M_u=1.0, V_u=1.0, f_cpe_override=-1.0)


# ─── WEB MIRING (PANJANG KANTILEVER) ────────────────────────────────────────


def _strip_props(b_top, b_cant, b_bot, h, tt, tb, t_web, dy=0.25):
    """Properti penampang dengan integrasi pita horizontal (metode independen)."""
    import math

    x_bot = (b_top - b_bot) / 2
    psi = math.atan((x_bot - b_cant) / h)
    t_h = t_web / math.cos(psi)
    A = S = I0 = 0.0
    y = dy / 2
    while y < h:
        if y < tt:
            w = b_top
        elif y > h - tb:
            w = b_top - 2 * (b_cant + (x_bot - b_cant) * y / h)
        else:
            w = 2 * t_h
        A += w * dy
        S += w * dy * y
        I0 += w * dy * y * y
        y += dy
    yt = S / A
    return A, yt, I0 - A * yt * yt, t_h


class TestInclinedWebs:
    KW = dict(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=8000.0)

    def test_vertical_default_equals_explicit_cantilever(self, res_c_torsion):
        r = calculate_box_girder(_inp(**self.KW, b_cant=2500.0))
        assert r.section.psi_deg == pytest.approx(0.0, abs=1e-9)
        assert r.section.I_g == pytest.approx(res_c_torsion.section.I_g)
        assert r.torsion.A_o == pytest.approx(res_c_torsion.torsion.A_o)

    def test_section_props_match_strip_integration(self):
        r = calculate_box_girder(_inp(**self.KW, b_cant=2000.0))
        A, yt, Ig, t_h = _strip_props(11000, 2000, 6000, 2500, 300, 500, 450)
        sec = r.section
        assert sec.b_cell_top == pytest.approx(7000.0)
        assert sec.psi_deg == pytest.approx(11.3099, rel=REL)
        assert sec.t_web_h == pytest.approx(t_h, rel=REL)
        assert sec.A_g == pytest.approx(A, rel=REL)
        assert sec.y_t == pytest.approx(yt, rel=REL)
        assert sec.I_g == pytest.approx(Ig, rel=2e-3)
        assert sec.b_w == pytest.approx(2 * t_h, rel=REL)

    def test_torsion_trapezoid_and_ratios(self):
        import math

        r = calculate_box_girder(_inp(**self.KW, b_cant=2000.0))
        t, rb = r.torsion, r.rebar
        t_h = 450 / math.cos(math.atan(500 / 2500))
        w_top = 11000 - 2 * (2000 + 0.2 * 150) - t_h
        w_bot = 11000 - 2 * (2000 + 0.2 * 2250) - t_h
        l_web = math.hypot(2100, (w_top - w_bot) / 2)
        assert t.w_top_cl == pytest.approx(w_top, rel=REL)
        assert t.w_bot_cl == pytest.approx(w_bot, rel=REL)
        assert t.A_o == pytest.approx((w_top + w_bot) / 2 * 2100, rel=REL)
        assert t.p_h == pytest.approx(w_top + w_bot + 2 * l_web, rel=REL)
        assert rb.ratio_top == pytest.approx(w_top / t.p_h, rel=REL)
        assert rb.ratio_web_left == pytest.approx(l_web / t.p_h, rel=REL)
        assert rb.ratio_cantilever == pytest.approx(4000 / 11000, rel=REL)

    def test_shear_bv_is_perpendicular_web_thickness(self):
        r = calculate_box_girder(_inp(**self.KW, b_cant=2000.0))
        assert r.shear_general.b_v == pytest.approx(450.0)

    def test_invalid_cantilever_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**self.KW, b_cant=5600.0)


# ─── MODE DESAIN A_s ────────────────────────────────────────────────────────


class TestAsDesign:
    def _design(self, **kw):
        # Mode spasi: pembulatan A_s memilih D terkecil pada s_pelat
        base = {**SECTION_A, "bar_mode": "spacing", **kw}
        return calculate_box_girder(_inp(**base, As_mode="design"))

    def test_minimal_As_satisfies_target(self):
        r = self._design(M_u=60000.0)
        d = r.as_design
        assert d is not None and d.ok
        assert d.A_s_req > 0

        def Mr(As):
            return calculate_box_girder(
                _inp(**{**SECTION_A, "M_u": 60000.0, "A_s": As})
            ).M_r_governing

        assert Mr(d.A_s_req) >= d.target - 0.5
        assert Mr(0.98 * d.A_s_req) < d.target
        assert d.A_s_prov >= d.A_s_req
        assert r.flexure.As_used == pytest.approx(d.A_s_prov, abs=1.0)
        assert r.M_r_governing >= d.target - 0.5

    def test_smallest_bar_chosen(self):
        import math

        d = self._design(M_u=60000.0).as_design
        n = int(6000 // 150) + 1
        assert d.n_bars == n
        smaller = [D for D in (13, 16, 19, 22, 25, 29, 32) if D < d.D]
        for D in smaller:
            assert n * math.pi * D * D / 4 < d.A_s_req

    def test_prestress_alone_enough(self):
        d = self._design(M_u=20000.0).as_design
        assert d.ok and d.A_s_req == 0 and d.A_s_prov == 0

    def test_impossible_design_flagged(self):
        r = self._design(M_u=400000.0)
        assert not r.as_design.ok
        assert r.status == "NOT OK"

    # 5.7.3.5 ikut syarat iterasi (prosedur geser umum)
    SHEAR = dict(M_u=60000.0, V_u=5000.0, T_u=8000.0, b_cant=2000.0)

    def _long_ok(self, As, D, s):
        # Sengkang sama dengan hasil desain (mode spasi mendesain sengkang)
        r = calculate_box_girder(_inp(**{**SECTION_A, **self.SHEAR, "A_s": As,
                                         "d_stirrup": D, "s": s}))
        return r.longitudinal.capacity >= r.longitudinal.demand

    def test_longitudinal_governs_and_minimal(self):
        r = self._design(**self.SHEAR)
        d = r.as_design
        assert d.ok and d.check_long and d.governs == "5.7.3.5"
        assert d.A_s_req > d.A_s_req_flex
        st = r.stirrup_design
        assert self._long_ok(d.A_s_req + 1.0, st.D, st.s)
        assert not self._long_ok(0.98 * d.A_s_req, st.D, st.s)
        assert r.status == "OK"
        names = {c.name: c for c in r.checks}
        assert names["Tulangan longitudinal akibat geser"].status == "OK"

    def test_flexure_governs_without_shear(self):
        d = self._design(M_u=60000.0).as_design
        assert d.check_long and d.governs == "lentur"
        assert d.A_s_req == pytest.approx(d.A_s_req_flex, abs=1.0)

    def test_segmental_skips_longitudinal(self):
        r = self._design(**self.SHEAR, segment_type="segmental_cip",
                         shear_procedure="segmental")
        d = r.as_design
        assert not d.check_long and d.governs == "lentur"
        assert all(s.T_dem is None for s in d.steps)


# ─── RESUME DIAMETER–SPASI ──────────────────────────────────────────────────


class TestRebarSchedule:
    def test_pick_bars(self):
        from kft_calc.modules.box_girder.core import _pick_bars

        D, n, A, ok = _pick_bars(5000.0, 6000.0, 150.0)
        assert (D, n, ok) == (13.0, 41, True)
        D, n, A, ok = _pick_bars(1e6, 6000.0, 150.0)
        assert D == 32.0 and not ok

    def test_schedule_rows_with_torsion(self, res_c_torsion):
        rows = {r.location: r for r in res_c_torsion.schedule}
        web = rows["Web kiri (A_l, muka luar)"]
        assert web.faces == 1 and web.status == "OK"
        assert web.A_prov >= web.A_req
        cell = rows["Pelat atas - di dalam sel (A_s + A_l)"]
        assert cell.A_req == pytest.approx(
            res_c_torsion.rebar.A_s_tension_total, abs=2.0
        )
        at_rows = [r for r in res_c_torsion.schedule if r.zone.startswith("at_")]
        assert {r.zone for r in at_rows} == {"at_top", "at_bot"}
        for r in at_rows:
            assert r.A_req == pytest.approx(
                res_c_torsion.torsion.At_s_req * 150.0, abs=0.2
            )
        stirrup = [r for r in res_c_torsion.schedule if "Sengkang" in r.location][0]
        assert stirrup.A_req == pytest.approx(
            res_c_torsion.torsion.leg_req * 150.0, rel=REL
        )


# ─── TENDON MULTI-LAYER & MODULUS PENAMPANG MODEL ──────────────────────────


class TestMultiTendon:
    @staticmethod
    def _layers(*pairs):
        from kft_calc.modules.box_girder.core import TendonLayer

        return [TendonLayer(id=f"T{i}", A_ps=a, y_p=y) for i, (a, y) in
                enumerate(pairs, 1)]

    def test_single_layer_equals_legacy_negative(self, res_b):
        # Contoh B: y_ps = 175 dari serat tarik (atas) -> y_p = 175 dari atas
        kw = {**SECTION_B, "M_u": 105250.0, "V_u": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        r = calculate_box_girder(_inp(**kw, tendons=self._layers((228 * 140.0, 175.0))))
        assert r.M_r_governing == pytest.approx(res_b.M_r_governing, rel=1e-6)
        assert r.section.d_p == pytest.approx(res_b.section.d_p)
        assert r.strain_compat.M_n == pytest.approx(res_b.strain_compat.M_n, rel=1e-6)

    def test_single_layer_equals_legacy_positive(self, res_a):
        # Contoh A: y_ps = 150 dari serat tarik (bawah) -> y_p = h - 150 dari atas
        kw = dict(SECTION_A)
        kw.pop("n_strands"), kw.pop("y_ps")
        r = calculate_box_girder(_inp(**kw, tendons=self._layers((76 * 140.0, 2350.0))))
        assert r.M_r_governing == pytest.approx(res_a.M_r_governing, rel=1e-6)
        assert r.section.d_p == pytest.approx(res_a.section.d_p)

    def test_resultant_negative_and_positive(self):
        layers = self._layers((3080.0, 150.0), (3080.0, 150.0), (6160.0, 750.0))
        kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        neg = calculate_box_girder(_inp(**kw, tendons=layers)).section
        y_c = (2 * 3080 * 150 + 6160 * 750) / 12320
        assert neg.A_ps == pytest.approx(12320.0)
        assert neg.y_p_c == pytest.approx(y_c, abs=0.1)
        assert neg.d_p == pytest.approx(2500.0 - y_c, abs=0.1)
        kw["moment_sign"] = MomentSign.POSITIVE
        kw["t_bot"] = 250.0
        pos = calculate_box_girder(_inp(**kw, tendons=layers)).section
        assert pos.d_p == pytest.approx(y_c, abs=0.1)
        assert [row["d_p"] for row in pos.tendon_rows] == [150.0, 150.0, 750.0]

    def test_strain_layers_grouped_and_deeper_strains_more(self):
        layers = self._layers((3080.0, 150.0), (3080.0, 150.0), (3080.0, 750.0))
        kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        sc = calculate_box_girder(_inp(**kw, tendons=layers)).strain_compat
        tend = [L for L in sc.layers if L.kind == "p"]
        assert len(tend) == 2  # dua tendon di y_p = 150 digabung
        deep, shallow = tend  # d terbesar (y_p = 150) lebih dulu
        assert deep.d > shallow.d
        assert deep.eps > shallow.eps

    def test_missing_tendon_data_rejected(self):
        kw = dict(SECTION_A)
        kw.pop("n_strands"), kw.pop("y_ps")
        with pytest.raises(ValidationError):
            _inp(**kw)

    def test_parser_user_format(self):
        from kft_calc.modules.box_girder.core import parse_tendon_text
        from kft_calc.modules.box_girder.defaults import DEFAULT_TENDON_TEXT

        td = parse_tendon_text(DEFAULT_TENDON_TEXT)
        assert len(td) == 34
        assert sum(t.A_ps for t in td) == pytest.approx(104720.0)
        assert td[0].id == "B1_P01_T01_L_SGPT" and td[0].y_p == 250.0
        rows = parse_tendon_text("id,A_ps,y_p\nT1,3080,150\nT2,3080,750")
        assert [(r.id, r.y_p) for r in rows] == [("T1", 150.0), ("T2", 750.0)]
        with pytest.raises(ValueError):
            parse_tendon_text("Aps T1 3080")


class TestSectionModulusOverride:
    def test_yt_and_Ig_from_Sc(self):
        St, Sb = 26736111931.0, 26689289383.0
        r = calculate_box_girder(
            _inp(**SECTION_B, M_u=50000.0, V_u=0.0, S_top_override=St,
                 S_bot_override=Sb)
        ).section
        yt = 2500.0 * Sb / (St + Sb)
        assert r.S_is_override
        assert r.y_t == pytest.approx(yt, abs=0.1)
        assert r.I_g == pytest.approx(St * yt, rel=1e-6)
        assert r.S_tension == pytest.approx(St, rel=1e-6)  # momen negatif: atas

    def test_Ig_with_Sc_top_gives_yt(self):
        Ix, St = 7.4e12, 7.4e12 / 1180.0  # y_t = 1180 mm (h = 2500)
        r = calculate_box_girder(
            _inp(**SECTION_B, M_u=50000.0, V_u=0.0, I_g_override=Ix,
                 S_top_override=St, S_bot_override=5.9e9)
        ).section
        assert r.I_g == pytest.approx(Ix, rel=1e-9)
        assert r.y_t == pytest.approx(Ix / St, abs=0.1)
        assert r.y_b == pytest.approx(2500.0 - Ix / St, abs=0.1)
        assert r.S_tension == pytest.approx(St, rel=1e-6)  # momen negatif: atas
        # Sc_top + I_g tanpa Sc_bottom juga sah
        _inp(**SECTION_B, M_u=1.0, V_u=0.0, I_g_override=Ix, S_top_override=St)

    def test_Sc_conflicts_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**SECTION_B, M_u=1.0, S_top_override=1e10)
        with pytest.raises(ValidationError):
            _inp(**SECTION_B, M_u=1.0, S_top_override=1e10, S_bot_override=1e10,
                 y_t_override=1200.0)

    def test_default_ui_case_runs(self):
        from kft_calc.modules.box_girder.core import parse_tendon_text
        from kft_calc.modules.box_girder.defaults import (
            DEFAULT_TENDON_TEXT,
            SECTION_DEFAULTS,
        )

        inp = BoxGirderInput(
            fc=50.0, fpe=1100.0, fy=420.0, d_duct=100.0, d_stirrup=19.0, s=150.0,
            tendons=parse_tendon_text(DEFAULT_TENDON_TEXT),
            d_s=SECTION_DEFAULTS["h"] - 100.0, A_s=20000.0, M_u=85000.0,
            V_u=9000.0, V_p=1500.0, T_u=8000.0, moment_sign=MomentSign.NEGATIVE,
            **SECTION_DEFAULTS,
        )
        r = calculate_box_girder(inp)
        assert r.section.A_g == pytest.approx(18579455.0, abs=1.0)
        assert r.section.y_p_c == pytest.approx(7844 / 34, abs=0.1)
        assert r.status in ("OK", "NOT OK")


def test_strain_figure_multi_layer():
    import xml.etree.ElementTree as ET

    from kft_calc.modules.box_girder.core import TendonLayer
    from kft_calc.modules.box_girder.figures import fig_strain

    kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}
    kw.pop("n_strands"), kw.pop("y_ps")
    tendons = [TendonLayer(id=f"T{i}", A_ps=3080.0, y_p=y)
               for i, y in enumerate((150.0, 150.0, 356.0, 750.0))]
    inp = _inp(**kw, tendons=tendons)
    res = calculate_box_girder(inp)
    svg = fig_strain(inp, res)
    ET.fromstring(svg)
    assert '"' not in svg and "\\" not in svg and "\n" not in svg
    n_tendon_layers = sum(1 for L in res.strain_compat.layers if L.kind == "p")
    assert n_tendon_layers == 3
    assert svg.count("MPa</text>") >= n_tendon_layers


class TestTendonXp:
    def test_parser_reads_xp(self):
        from kft_calc.modules.box_girder.core import parse_tendon_text
        from kft_calc.modules.box_girder.defaults import DEFAULT_TENDON_TEXT

        td = {t.id: t for t in parse_tendon_text(DEFAULT_TENDON_TEXT)}
        assert len(td) == 34
        assert td["B1_P01_T02_L_SGPT"].x_p == -2750.0
        assert td["B1_P01_T13_R_SG09"].x_p == 4400.0
        rows = parse_tendon_text("T1 3080 150 -1100\nT2 3080 150")
        assert rows[0].x_p == -1100.0 and rows[1].x_p is None

    def test_xp_does_not_change_capacity(self):
        from kft_calc.modules.box_girder.core import TendonLayer

        kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        a = [TendonLayer(id="T1", A_ps=3080.0, y_p=150.0)]
        b = [TendonLayer(id="T1", A_ps=3080.0, y_p=150.0, x_p=-1500.0)]
        ra = calculate_box_girder(_inp(**kw, tendons=a))
        rb = calculate_box_girder(_inp(**kw, tendons=b))
        assert ra.M_r_governing == rb.M_r_governing

    def test_xp_outside_section_rejected(self):
        from kft_calc.modules.box_girder.core import TendonLayer

        kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        with pytest.raises(ValidationError):
            _inp(**kw, tendons=[TendonLayer(A_ps=3080.0, y_p=150.0, x_p=6000.0)])

    def test_figure_places_tendon_at_xp(self):
        import re

        from kft_calc.modules.box_girder.core import TendonLayer
        from kft_calc.modules.box_girder.figures import fig_section

        kw = {**SECTION_B, "M_u": 50000.0, "V_u": 0.0, "d_duct": 0.0}
        kw.pop("n_strands"), kw.pop("y_ps")
        inp = _inp(**kw, tendons=[TendonLayer(A_ps=3080.0, y_p=150.0, x_p=-2000.0),
                                  TendonLayer(A_ps=3080.0, y_p=150.0, x_p=2000.0)])
        svg = fig_section(inp, calculate_box_girder(inp))
        xs = sorted(float(m) for m in re.findall(
            r"<circle cx='([\d.]+)' cy='[\d.]+' r='3.0' fill='#c0392b'", svg))
        # simetris terhadap centerline gambar
        k = min(500.0 / 11000.0, 230.0 / 2500.0)
        assert len(xs) >= 2
        assert xs[-1] - xs[0] == pytest.approx(4000.0 * k, abs=0.3)


# ─── f_pe PER TENDON ────────────────────────────────────────────────────────


class TestTendonFpe:
    KW = {k: v for k, v in {**SECTION_B, "M_u": 50000.0, "V_u": 0.0}.items()
          if k not in ("n_strands", "y_ps")}

    @staticmethod
    def _td(*rows):
        from kft_calc.modules.box_girder.core import TendonLayer

        return [TendonLayer(id=f"T{i}", A_ps=a, y_p=y, f_pe=f)
                for i, (a, y, f) in enumerate(rows, 1)]

    def test_uniform_per_tendon_equals_global(self):
        glob = calculate_box_girder(_inp(**self.KW, tendons=self._td(
            (3080.0, 150.0, None), (3080.0, 750.0, None))))
        per = calculate_box_girder(_inp(**self.KW, tendons=self._td(
            (3080.0, 150.0, 1100.0), (3080.0, 750.0, 1100.0))))
        assert per.M_r_governing == pytest.approx(glob.M_r_governing, rel=1e-9)
        assert per.min_reinf.M_cr == pytest.approx(glob.min_reinf.M_cr, rel=1e-9)
        assert per.strain_compat.M_n == pytest.approx(glob.strain_compat.M_n,
                                                      rel=1e-9)

    def test_prestress_force_and_force_centroid(self):
        r = calculate_box_girder(_inp(**self.KW, tendons=self._td(
            (3080.0, 150.0, 1000.0), (3080.0, 750.0, 1200.0)))).section
        P = 3080 * 1000 + 3080 * 1200
        assert r.P_e == pytest.approx(P / 1e3, abs=0.1)
        assert r.f_pe_avg == pytest.approx(1100.0, abs=0.01)
        y_P = (3080 * 1000 * 150 + 3080 * 1200 * 750) / P  # momen negatif
        assert r.y_ps_P == pytest.approx(y_P, abs=0.1)
        assert r.e == pytest.approx(r.y_tension - y_P, abs=0.2)
        assert r.d_p == pytest.approx(2500.0 - 450.0, abs=0.1)  # titik berat luas

    def test_strain_layer_sums_sub_tendons(self):
        from kft_calc.modules.box_girder.core import _strand_stress

        r = calculate_box_girder(_inp(**self.KW, tendons=self._td(
            (3080.0, 150.0, 1000.0), (3080.0, 150.0, 1200.0))))
        L = [x for x in r.strain_compat.layers if x.kind == "p"][0]
        de = L.d_eps
        e0_avg = L.e0
        # dekompresi sama untuk kedua sub-tendon: e0_i = f_i/Ep + (e0_avg - 1100/Ep)
        dec = e0_avg - 1100.0 / 197000.0
        T = sum(3080 * _strand_stress(f / 197000.0 + dec + de) for f in (1000, 1200))
        assert L.T == pytest.approx(T / 1e3, rel=1e-3)

    def test_tendon_fpe_below_half_fpu_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**self.KW, tendons=self._td((3080.0, 150.0, 800.0)))

    def test_parser_reads_fpe(self):
        from kft_calc.modules.box_girder.core import parse_tendon_text
        from kft_calc.modules.box_girder.defaults import DEFAULT_TENDON_TEXT

        td = {t.id: t for t in parse_tendon_text(DEFAULT_TENDON_TEXT)}
        assert td["B1_P01_T01_L_SGPT"].f_pe == pytest.approx(1054.082222)
        rows = parse_tendon_text(
            "T1 3080 150 -1100 1120.5\nT2 3080 150 900\nT3 3080 150"
        )
        assert (rows[0].x_p, rows[0].f_pe) == (-1100.0, 1120.5)
        assert (rows[1].x_p, rows[1].f_pe) == (900.0, None)
        assert (rows[2].x_p, rows[2].f_pe) == (None, None)


# ─── SKETSA PENULANGAN ──────────────────────────────────────────────────────


class TestRebarSketch:
    @staticmethod
    def _cases():
        from kft_calc.modules.box_girder.core import parse_tendon_text
        from kft_calc.modules.box_girder.defaults import (
            DEFAULT_TENDON_TEXT,
            SECTION_DEFAULTS,
        )

        default = BoxGirderInput(
            fc=50.0, fpe=1100.0, fy=420.0, d_duct=100.0, d_stirrup=19.0, s=150.0,
            tendons=parse_tendon_text(DEFAULT_TENDON_TEXT),
            d_s=SECTION_DEFAULTS["h"] - 100.0, A_s=20000.0, M_u=85000.0,
            V_u=9000.0, V_p=1500.0, T_u=30000.0, moment_sign=MomentSign.NEGATIVE,
            **{k: v for k, v in SECTION_DEFAULTS.items() if k != "b_e_override"},
        )
        return [
            _inp(**SECTION_A),
            _inp(**SECTION_B, M_u=85000.0, V_u=9000.0, V_p=1500.0, T_u=8000.0),
            _inp(**{**SECTION_A, "M_u": 60000.0, "V_u": 5000.0, "T_u": 8000.0,
                    "b_cant": 2000.0}),
            default,
        ]

    def test_svg_valid_and_bar_counts(self):
        import re
        import xml.etree.ElementTree as ET

        from kft_calc.modules.box_girder.figures import (
            C_STEEL,
            MAX_BARS_DRAWN,
            fig_rebar,
        )

        for inp in self._cases():
            res = calculate_box_girder(inp)
            svg = fig_rebar(inp, res)
            ET.fromstring(svg)
            assert '"' not in svg and "\\" not in svg and "\n" not in svg
            rows = [r for r in res.schedule
                    if r.D and r.status != "tidak perlu"
                    and r.zone not in ("stirrup", "at_top", "at_bot")]
            # Semua batang (maks. batas tampilan per baris) tergambar
            n_expected = sum(min(r.n, MAX_BARS_DRAWN) for r in rows)
            n_drawn = (len(re.findall(rf"fill='{C_STEEL}'", svg)) - 1  # - legenda
                       + len(re.findall(r"fill='#d35400'", svg)))
            assert n_drawn >= n_expected - 2 * len(rows)
            for r in rows:
                assert f"{r.n} D{r.D:.0f}" in svg
            assert "Sengkang tertutup" in svg
            if res.torsion.required:
                assert svg.count(" transversal (") == 2

    def test_schedule_rows_have_zone(self):
        for inp in self._cases():
            res = calculate_box_girder(inp)
            zones = {r.zone for r in res.schedule}
            assert "stirrup" in zones and "" not in zones

    def test_cover_too_large_rejected(self):
        with pytest.raises(ValidationError):
            _inp(**SECTION_A, cover=200.0)


# ─── MODE ITERASI PENULANGAN ────────────────────────────────────────────────


class TestBarModes:
    SHEAR = dict(M_u=60000.0, V_u=5000.0, T_u=8000.0, b_cant=2000.0,
                 As_mode="design")

    def _run(self, mode, **kw):
        return calculate_box_girder(_inp(**{**SECTION_A, **self.SHEAR,
                                            "bar_mode": mode, **kw}))

    def test_select_bars_diameter_mode(self):
        import math

        from kft_calc.modules.box_girder.core import (
            BarMode,
            _bar_area,
            _select_bars,
        )

        sel = _select_bars(20000.0, 6000.0, 1, BarMode.DIAMETER, 150.0, 25.0)
        assert sel["s"] % 50 == 0 and sel["s"] <= 450
        assert sel["A_prov"] >= 20000.0 and sel["ok"]
        # Spasi 50 mm lebih besar tidak memenuhi (hasil minimal)
        n_next = int(6000.0 // (sel["s"] + 50)) + 1
        assert n_next * _bar_area(25.0) < 20000.0
        # Spasi minimum (5.10.3.1.2): D32 ke 2 x kebutuhan sangat besar
        tight = _select_bars(1e6, 6000.0, 1, BarMode.DIAMETER, 150.0, 32.0)
        # D32 tunggal tidak muat -> bundle 2D32, tetap terlalu kecil
        assert not tight["ok"] and tight["status"] == "2D32 terlalu kecil"
        assert tight["bundle"] == 2
        # spasi minimum bundle: d_eq = sqrt(2) 32 = 45.3; 45.3 + 1.5 d_eq -> 150
        assert math.isclose(tight["s"], 150.0)

    def test_select_transverse_modes(self):
        from kft_calc.modules.box_girder.core import (
            BarMode,
            _bar_area,
            _select_transverse,
        )

        q = 1.9  # mm2/mm
        sp = _select_transverse(q, BarMode.SPACING, 150.0, 19.0, 300.0)
        assert sp["D"] == 22.0 and sp["ok"]  # D19 = 283.5 < 285 mm2
        di = _select_transverse(q, BarMode.DIAMETER, 150.0, 19.0, 300.0)
        assert di["s"] == 100.0 and _bar_area(19.0) / di["s"] >= q
        ck = _select_transverse(q, BarMode.CHECK, 150.0, 19.0, 300.0)
        assert not ck["ok"]
        cap = _select_transverse(0.1, BarMode.DIAMETER, 150.0, 19.0, 300.0)
        assert cap["s"] == 300.0  # dibatasi s_max

    def test_stirrups_designed_and_capacity_recomputed(self):
        for mode in ("spacing", "diameter"):
            r = self._run(mode, D_slab_bar=32.0, D_web_bar=19.0)
            st = r.stirrup_design
            assert st.ok and st.mode == mode
            assert st.A_bar / st.s >= st.q * (1 - 1e-6) and st.s <= st.s_max
            # Kapasitas dihitung ulang dengan sengkang hasil desain
            assert r.shear_general.s_max >= st.s
            assert r.torsion.leg_prov == pytest.approx(st.A_bar / st.s, rel=1e-3)
            assert r.status == "OK"
        assert self._run("diameter").stirrup_design.D == 19.0  # input D tetap

    def test_at_designed_separately(self):
        r = self._run("diameter", D_at=13.0, s_at=200.0)
        at, st = r.at_design, r.stirrup_design
        assert at.D == 13.0 and st.D == 19.0
        assert at.A_bar / at.s >= at.q * (1 - 1e-6)
        rows = {x.zone: x for x in r.schedule}
        assert rows["at_top"].D == 13.0 and rows["at_top"].spacing == at.s

    def test_check_mode_flags_insufficient_rows(self):
        r = self._run("check", D_slab_bar=13.0)
        bad = [c for c in r.checks if c.name.startswith("Resume tulangan")]
        assert bad and all(c.status == "NOT OK" for c in bad)
        assert r.status == "NOT OK"



class TestBundleAndLegs:
    def test_bundle_spacing_mode(self):
        from kft_calc.modules.box_girder.core import BarMode, _bar_area, _select_bars

        n = int(6000 // 150) + 1
        single = _select_bars(n * _bar_area(32.0) * 0.99, 6000.0, 1, BarMode.SPACING,
                              150.0, 25.0)
        assert single["bundle"] == 1 and single["D"] == 32.0
        need = n * _bar_area(32.0) * 1.3  # > D32 tunggal
        b = _select_bars(need, 6000.0, 1, BarMode.SPACING, 150.0, 25.0)
        assert b["bundle"] == 2 and b["ok"]
        assert b["A_prov"] == pytest.approx(n * 2 * _bar_area(b["D"]))
        smaller = [d for d in (13, 16, 19, 22, 25, 29, 32) if d < b["D"]]
        assert all(n * 2 * _bar_area(d) < need for d in smaller)

    def test_bundle_diameter_mode(self):
        from kft_calc.modules.box_girder.core import BarMode, _select_bars

        b = _select_bars(60000.0, 6000.0, 1, BarMode.DIAMETER, 150.0, 32.0)
        assert b["bundle"] == 2 and b["ok"] and b["A_prov"] >= 60000.0
        assert b["s"] >= 150.0 and b["s"] % 50 == 0

    def test_more_legs_increase_shear_capacity(self):
        base = _inp(**{**SECTION_B, "M_u": 85000.0, "V_u": 9000.0, "V_p": 1500.0,
                       "T_u": 8000.0})
        r2 = calculate_box_girder(base)
        r4 = calculate_box_girder(base.model_copy(update={"n_legs": 4}))
        g2, g4 = r2.shear_general, r4.shear_general
        assert g4.Av_s_prov == pytest.approx(2 * g2.Av_s_prov, rel=1e-6)
        assert g4.V_s > g2.V_s
        # Kaki luar: (A_v/s)/n + A_t/s; A_t tetap per kaki luar
        t4 = r4.torsion
        assert t4.leg_req == pytest.approx(g4.Av_s_req / 4 + t4.At_s_req, rel=1e-3)

    def test_auto_legs_design_and_vn_max(self):
        kw = {**SECTION_B, "M_u": 85000.0, "V_p": 0.0, "T_u": 8000.0,
              "As_mode": "design", "bar_mode": "spacing", "D_slab_bar": 32.0}
        big = calculate_box_girder(_inp(**kw, V_u=20000.0))
        st = big.stirrup_design
        assert st.ok and st.n_legs > 2 and not st.vn_exceeded
        # n minimal: satu kaki lebih sedikit tidak cukup dengan D32
        if st.n_legs > 2:
            prev = calculate_box_girder(_inp(**kw, V_u=20000.0,
                                             n_legs_max=st.n_legs - 1))
            assert not prev.stirrup_design.ok
        crush = calculate_box_girder(_inp(**kw, V_u=60000.0))
        sc = crush.stirrup_design
        assert sc.vn_exceeded and "V_n,maks" in sc.status and sc.n_legs == 2
        names = {c.name: c for c in crush.checks}
        assert names["Batas atas geser, V_u/phi <= V_n,maks"].status == "NOT OK"


# ─── GAMBAR NOTASI INPUT DAN HELP UI ────────────────────────────────────────


class TestInputNotation:
    GEO = {"h": 3000.0, "b_top": 11200.0, "t_top": 400.0, "b_bot": 6300.0,
           "t_bot": 400.0, "t_web": 600.0, "d_duct": 100.0}

    @staticmethod
    def _text(svg: str) -> str:
        import re
        import xml.etree.ElementTree as ET

        ET.fromstring(svg)  # SVG valid
        assert '"' not in svg  # aman untuk Typst/streamlit
        return re.sub(r"<[^>]+>", "", svg)

    def test_geometry_labels_and_values(self):
        from kft_calc.modules.box_girder.figures import fig_input_geometry

        txt = self._text(fig_input_geometry(self.GEO))
        for word in ("batas = 11200", "tatas = 400", "bbawah = 6300", "h = 3000",
                     "tweb = 600", "Ao", "ph", "Sctop"):
            assert word in txt
        assert "bkant" not in txt  # web vertikal tanpa input b_kant

    def test_sloped_web_and_csv_names(self):
        from kft_calc.modules.box_girder.figures import fig_input_geometry

        assert "bkant = 2000" in self._text(
            fig_input_geometry({**self.GEO, "b_cant": 2000.0}))
        txt = self._text(fig_input_geometry(self.GEO, csv_names=True))
        for word in ("hf_top", "hf_bottom", "b_bottom", "bw/2", "Ix/Sc_top", "Ph"):
            assert word in txt

    def test_tendon_origin(self):
        from kft_calc.modules.box_girder.core import TendonLayer
        from kft_calc.modules.box_girder.figures import fig_input_tendon

        tds = [TendonLayer(id="T_1", A_ps=3080.0, y_p=250.0, x_p=-2750.0),
               TendonLayer(id="T2", A_ps=3080.0, y_p=250.0)]
        txt = self._text(fig_input_tendon(self.GEO, tds))
        for word in ("(0, 0)", "serat atas", "centerline box", "yp = 250",
                     "xp = -2750", "T_1"):
            assert word in txt
        assert "beton bertulang" in self._text(fig_input_tendon(self.GEO, []))


@pytest.mark.parametrize("page", ["Satu penampang", "Batch semua section"])
def test_every_ui_input_has_help(page):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    import kft_calc.modules.box_girder.ui as ui_mod

    at = AppTest.from_file(str(Path(ui_mod.__file__)), default_timeout=60)
    at.session_state["page"] = page
    at.run()
    assert not at.exception
    widgets = [*at.number_input, *at.selectbox, *at.radio, *at.checkbox,
               *at.text_input, *at.text_area]
    assert widgets
    missing = [w.label for w in widgets if not (w.help or "").strip()]
    assert not missing, f"Input tanpa help: {missing}"


class TestMinSpacingExact:
    """Spasi minimum longitudinal 5.10.3.1.2 / 5.10.3.1.5 tanpa pembulatan."""

    def test_values(self):
        from kft_calc.modules.box_girder.core import _s_min_long

        assert _s_min_long(32) == pytest.approx(80.0)  # 32 + 1.5*32
        assert _s_min_long(13) == pytest.approx(51.0)  # 13 + 38
        d = 2 ** 0.5 * 32
        assert _s_min_long(32, 2) == pytest.approx(2.5 * d)  # 113.1

    def test_spacing_mode_bundle_125_ok(self):
        """2D32 @125: s_min 113 mm -> OK (dulu dibulatkan 150 -> NOT OK)."""
        from kft_calc.modules.box_girder.core import BarMode, _select_bars

        r = _select_bars(75113.0, 6300.0, 1, BarMode.SPACING, 125.0, 32.0)
        assert (r["D"], r["bundle"], r["n"]) == (32.0, 2, 51)
        assert r["ok"] and r["status"] == "OK"
        r = _select_bars(75113.0, 6300.0, 1, BarMode.SPACING, 100.0, 32.0)
        assert r["bundle"] == 2 and r["status"] == "spasi < minimum"

    def test_check_mode_spacing(self):
        from kft_calc.modules.box_girder.core import BarMode, _select_bars

        r = _select_bars(1000.0, 6300.0, 1, BarMode.CHECK, 75.0, 32.0)
        assert not r["ok"] and r["status"] == "spasi < minimum"
        r = _select_bars(1000.0, 6300.0, 1, BarMode.CHECK, 80.0, 32.0)
        assert r["ok"]

    def test_diameter_mode_rounded(self):
        """Mode diameter: spasi hasil tetap kelipatan 50 mm."""
        from kft_calc.modules.box_girder.core import BarMode, _select_bars

        r = _select_bars(60000.0, 6300.0, 1, BarMode.DIAMETER, 150.0, 32.0)
        assert r["s"] % 50 == 0
