# ruff: noqa: E501
"""
Unit tests batch desain tulangan box girder (data sintetis, bukan CSV klien)
dan dukungan penampang tanpa tendon (beton bertulang).
"""

import io

import pandas as pd
import pytest

from kft_calc.modules.box_girder.batch import (
    BatchSettings,
    build_input,
    envelope_wide,
    fcpe_from_stress,
    read_fcpe,
    read_forces,
    read_properties,
    run_batch,
)
from kft_calc.modules.box_girder.core import (
    BoxGirderInput,
    MomentSign,
    calculate_box_girder,
)

# ── Data sintetis: 2 elemen x I/J, satu tanpa tendon ──
PROPS_CSV = """﻿Station,Elem,Part,H,b_top,hf_top,b_bottom,hf_bottom,bw,be,A,Ao,Ph,Sc_top,Sc_bottom,Ix,Aps T1,yp T1,xp T1,fpe T1,Aps T2,yp T2,xp T2,fpe T2
0,1,I[1],3000,11200,400,6300,400,1200,250,9.46e6,1.58e7,17000,8.29e9,6.73e9,1.19e13,0,,,,0,,,
5,1,J[2],3000,11200,400,6300,400,1200,250,9.46e6,1.58e7,17000,8.29e9,6.73e9,1.19e13,3080,2850,-2500,1100,3080,2850,2500,400
5,2,I[2],3000,11200,400,6300,400,1200,250,9.46e6,1.58e7,17000,8.29e9,6.73e9,1.19e13,3080,2850,-2500,1100,3080,2850,2500,1120
"""
FORCES_CSV = """﻿Elem,Load,Part,Axial(kN),Shear-y(kN),Shear-z(kN),Torsion(kN·m),Moment-y(kN·m),Moment-z(kN·m)
1,K1,I[1],0,0,10,5,20,0
1,K2,I[1],-100,0,-50,10,-30,0
1,K1,J[2],0,0,2000,1500,30000,0
1,K2,J[2],1000,0,-4000,3000,25000,0
2,K1,I[2],0,0,2500,500,32000,0
2,K2,I[2],0,0,-3000,800,-9000,0
"""
SIG = "Sig-xx(Summation)(kN/m²)"
SIG_CSV = f"""﻿Elem,Load,Part,SectionPosition,{SIG}
1,PR,I[1],Pos-1,0
1,PR,I[1],Pos-2,0
1,PR,I[1],Pos-3,0
1,PR,I[1],Pos-4,0
1,PR,J[2],Pos-1,2000
1,PR,J[2],Pos-2,1000
1,PR,J[2],Pos-3,-11000
1,PR,J[2],Pos-4,-10000
2,PR,I[2],Pos-1,-3000
2,PR,I[2],Pos-2,-1000
2,PR,I[2],Pos-3,-9000
2,PR,I[2],Pos-4,-9000
"""


def _df(text: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(text))


@pytest.fixture
def data():
    return (read_properties(_df(PROPS_CSV)), read_forces(_df(FORCES_CSV)),
            read_fcpe(_df(SIG_CSV)))


# ─── BETON BERTULANG (TANPA TENDON) ─────────────────────────────────────────


RC = dict(fc=50.0, fpe=1100.0, fy=420.0, d_duct=100.0, s=150.0, d_stirrup=19.0,
          tendons=[], h=3000.0, b_top=11200.0, t_top=400.0, b_bot=6300.0,
          t_bot=400.0, t_web=600.0, d_s=2900.0)


class TestReinforcedConcrete:
    def test_flexure_hand_calc(self):
        r = calculate_box_girder(BoxGirderInput(
            **RC, A_s=20000.0, M_u=1000.0, V_u=0.0, moment_sign=MomentSign.POSITIVE))
        a1 = r.material.alpha1
        a = 20000 * 420 / (a1 * 50 * 11200)
        Mn = 20000 * 420 * (2900 - a / 2) / 1e6
        assert r.section.A_ps == 0
        assert r.flexure.a == pytest.approx(a, abs=0.1)
        assert r.flexure.M_n == pytest.approx(Mn, rel=1e-4)
        assert r.flexure.phi == pytest.approx(0.90)  # 5.5.4.2-2, kontrol-tarik
        assert r.min_reinf.gamma3 == pytest.approx(0.67)
        assert r.strain_compat is None

    def test_phi_rc_formula_compression_side(self):
        from kft_calc.modules.box_girder.core import _phi_flexure

        assert _phi_flexure(0.0035, 1.0, prestressed=False) == pytest.approx(
            0.75 + 0.15 * 0.0015 / 0.003)
        assert _phi_flexure(0.0035, 1.0, prestressed=True) == pytest.approx(
            0.75 + 0.25 * 0.0015 / 0.003)

    def test_zero_steel_design_runs(self):
        r = calculate_box_girder(BoxGirderInput(
            **RC, A_s=0.0, As_mode="design", bar_mode="spacing", M_u=0.0,
            V_u=0.0, moment_sign=MomentSign.NEGATIVE))
        assert r.as_design.M_r0 == 0.0 and r.as_design.A_s_req == 0.0
        r.model_dump(mode="json")  # tanpa rasio tak hingga


# ─── PEMBACA CSV & MASUKAN ──────────────────────────────────────────────────


class TestReaders:
    def test_properties(self, data):
        secs, _, _ = data
        by = {s.key: s for s in secs}
        assert by[(1, "I[1]")].tendons == []  # Aps = 0 -> tanpa tendon
        s = by[(1, "J[2]")]
        assert len(s.tendons) == 2 and s.tendons[1].f_pe == 400.0
        assert s.geometry["bw"] == 1200 and s.geometry["I_g_override"] == 1.19e13

    def test_forces_and_fcpe(self, data):
        _, forces, fcpe = data
        assert [f["load"] for f in forces[(1, "J[2]")]] == ["K1", "K2"]
        assert fcpe[(1, "J[2]")] == {"top": 1500.0, "bot": -10500.0}
        assert fcpe_from_stress(-10500.0) == pytest.approx(10.5)
        assert fcpe_from_stress(1500.0) == 0.0  # tarik -> 0 (keputusan User)

    def test_build_input_sign_and_fcpe(self, data):
        secs, forces, fcpe = data
        by = {s.key: s for s in secs}
        st = BatchSettings(low_fpe="ignore")
        sec = by[(2, "I[2]")]
        pos = build_input(sec, forces[sec.key][0], fcpe[sec.key], st)
        neg = build_input(sec, forces[sec.key][1], fcpe[sec.key], st)
        assert pos.moment_sign == MomentSign.POSITIVE and pos.M_u == 32000.0
        assert pos.f_cpe_override == pytest.approx(9.0)  # bawah = serat tarik
        assert neg.moment_sign == MomentSign.NEGATIVE
        assert neg.f_cpe_override == pytest.approx(2.0)  # atas rata-rata -2000
        assert pos.t_web == 600.0 and pos.d_s == 2900.0 and pos.V_p == 0.0
        assert pos.V_u == 2500.0 and neg.V_u == 3000.0

    def test_low_fpe_policies(self, data):
        secs, forces, fcpe = data
        sec = {s.key: s for s in secs}[(1, "J[2]")]
        fo = forces[sec.key][0]
        ign = build_input(sec, fo, fcpe[sec.key], BatchSettings(low_fpe="ignore"))
        assert [t.id for t in ign.tendons] == ["T1"]
        keep = build_input(sec, fo, fcpe[sec.key], BatchSettings(low_fpe="keep"))
        assert len(keep.tendons) == 2 and keep.allow_low_fpe
        with pytest.raises(ValueError):
            build_input(sec, fo, fcpe[sec.key], BatchSettings(low_fpe="skip"))


# ─── BATCH & ENVELOPE ───────────────────────────────────────────────────────


class TestBatch:
    @pytest.mark.parametrize("mode", ["spacing", "diameter"])
    def test_run_and_envelope(self, data, mode):
        secs, forces, fcpe = data
        res = run_batch(secs, forces, fcpe, BatchSettings(bar_mode=mode))
        assert len(res.runs) == 6 and not res.errors
        assert any("beton bertulang" in w for w in res.warnings)
        assert any("f_pe < 0.5 f_pu" in w for w in res.warnings)
        det = res.detail
        for row in res.envelope[res.envelope.demand > 0].itertuples():
            sub = det[(det.elem == row.elem) & (det.part == row.part)
                      & (det.zone == row.zone)]
            if row.zone in ("stirrup", "at_top", "at_bot"):
                q = (sub.A_req / sub.s).max()
                assert row.demand == pytest.approx(q)
            else:
                assert row.A_req == pytest.approx(sub.A_req.max())
            if mode == "spacing":
                assert row.D == sub[sub.A_req > 0].D.max() or row.zone in (
                    "stirrup", "at_top", "at_bot")
            else:
                assert row.s % 50 == 0
        assert not envelope_wide(res.envelope).empty
        assert set(res.governing) <= {s.key for s in secs}

    def test_summary_is_max_over_stationing(self, data):
        secs, forces, fcpe = data
        res = run_batch(secs, forces, fcpe, BatchSettings())
        env = res.envelope
        for r in res.summary.itertuples():
            assert r.demand == pytest.approx(env[env.zone == r.zone].demand.max())

    def test_outputs(self, data):
        from kft_calc import OutputFormat
        from kft_calc.modules.box_girder.batch_figures import build_batch_figures
        from kft_calc.modules.box_girder.batch_output import (
            critical_cases,
            default_header,
            reports_zip,
            summary_pdf,
            to_excel,
        )

        secs, forces, fcpe = data
        res = run_batch(secs, forces, fcpe, BatchSettings())
        figs = build_batch_figures(res.envelope, "spacing")
        assert figs and all('"' not in v and "\n" not in v for v in figs.values())
        assert to_excel(res)[:2] == b"PK"
        typ = summary_pdf(res, default_header(), OutputFormat.TYP).decode()
        assert "Envelope Penulangan per Section" in typ
        assert summary_pdf(res, default_header())[:4] == b"%PDF"
        z, errs = reports_zip(critical_cases(res)[:1], res, forces, fcpe,
                              default_header())
        assert z[:2] == b"PK" and not errs


def test_plot_shows_stations_without_requirement():
    """Station tanpa baris bagian (torsi diabaikan) tampil nol, bukan dilompati."""
    from kft_calc.modules.box_girder.batch_figures import _per_station, fig_zone

    base = {"elem": 1, "part": "I[1]", "n": 10, "load": "K1", "n_bad": 0}
    rows = []
    for sta, has_web in ((0.0, True), (5.0, False), (10.0, True)):
        rows.append({**base, "station": sta, "zone": "stirrup", "A_req": 100.0,
                     "demand": 1.0, "D": 13.0, "s": 150.0, "A_prov": 132.0,
                     "status": "OK"})
        if has_web:
            rows.append({**base, "station": sta, "zone": "web_left", "A_req": 900.0,
                         "demand": 900.0, "D": 13.0, "s": 200.0, "A_prov": 1000.0,
                         "status": "OK"})
    env = pd.DataFrame(rows)
    data = _per_station(env, "web_left", [0.0, 5.0, 10.0, 15.0])
    by = {r.station: r for r in data.itertuples()}
    assert by[5.0].A_req == 0.0 and by[5.0].status == "tidak perlu"
    assert by[15.0].status == "tidak dihitung" and pd.isna(by[15.0].A_req)
    svg = fig_zone(env, "web_left", "spacing", stations=[0.0, 5.0, 10.0, 15.0])
    assert "tidak perlu" in svg and "tidak dihitung" in svg
    assert "='nan" not in svg  # tidak ada koordinat NaN


# ─── GAYA vs KAPASITAS ──────────────────────────────────────────────────────


def test_capacity_summary_hand_check():
    """phi T_n = phi 2 A_o (A_t/s) f_y cot(theta) lambda_duct, A_t/s sisa geser."""
    import math

    from kft_calc.modules.box_girder.core import parse_tendon_text
    from kft_calc.modules.box_girder.defaults import (
        DEFAULT_TENDON_TEXT,
        FORCE_DEFAULTS,
        SECTION_DEFAULTS,
    )

    inp = BoxGirderInput(
        fc=50.0, fpe=1100.0, fy=420.0, d_duct=100.0, s=150.0, d_stirrup=19.0,
        tendons=parse_tendon_text(DEFAULT_TENDON_TEXT),
        d_s=SECTION_DEFAULTS["h"] - 100.0, A_s=20000.0, As_mode="design",
        bar_mode="spacing", D_slab_bar=32.0, D_web_bar=22.0,
        moment_sign=MomentSign.NEGATIVE, **FORCE_DEFAULTS, **SECTION_DEFAULTS,
    )
    r = calculate_box_girder(inp)
    c, g, t, st = r.capacity, r.shear_general, r.torsion, r.stirrup_design
    assert c.M_u == pytest.approx(-FORCE_DEFAULTS["M_u"], abs=0.1)
    assert c.phi_M_n == -r.M_r_governing
    assert c.phi_V_n == pytest.approx(2 * g.phi_V_n, abs=0.2)
    At = min(math.pi * st.D**2 / 4 / st.s - g.Av_s_req / 2,
             r.at_design.A_bar / r.at_design.s)
    phiTn = 0.9 * 2 * t.A_o * At * 420 * g.cot_theta * g.lambda_duct / 1e6
    assert c.phi_T_n == pytest.approx(phiTn, rel=1e-3)
    assert c.phi_T_n >= c.T_u  # A_t hasil desain memenuhi torsi


def test_torsion_ratio_ignores_neglected_torsion():
    from kft_calc.modules.box_girder.batch_figures import capacity_by_station

    runs = pd.DataFrame([
        {"station": 0.0, "T_u": 500.0, "phi_T_n": 0.0, "T_lim": 1000.0},
        {"station": 5.0, "T_u": 2000.0, "phi_T_n": 1500.0, "T_lim": 1000.0},
    ])
    d = capacity_by_station(runs, "T").set_index("station")
    assert d.loc[0.0, "ratio"] == pytest.approx(0.5)  # di bawah ambang: tidak gagal
    assert d.loc[5.0, "ratio"] == pytest.approx(2000 / 1500)


def test_verify_installed_and_capacity_plots(data):
    from kft_calc.modules.box_girder.batch import verify_installed
    from kft_calc.modules.box_girder.batch_figures import build_capacity_figures
    from kft_calc.modules.box_girder.batch_output import default_header, summary_pdf

    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings())
    assert {"phi_M_n", "phi_V_n", "phi_T_n"} <= set(res.runs.columns)
    inst = verify_installed(res, forces, fcpe)
    assert len(inst) == len(res.runs) and (inst.status != "ERROR").all()
    # A_s terpasang = maksimum hasil desain per tanda momen pada section itu
    for r in inst.itertuples():
        sub = res.runs[(res.runs.elem == r.elem) & (res.runs.part == r.part)
                       & ((res.runs.My < 0) == (r.My < 0))]
        assert r.A_s == pytest.approx(sub.As_prov.max())
    res.installed = inst
    figs = build_capacity_figures(inst)
    assert set(figs) == {"M", "V", "T"}
    assert all("='nan" not in v for v in figs.values())
    from kft_calc import OutputFormat

    typ = summary_pdf(res, default_header(), OutputFormat.TYP,
                      basis="installed").decode()
    assert "tulangan envelope terpasang" in typ


class TestZonePlotLegsBundle:
    """Plot per bagian menampilkan kaki sengkang > 2 dan bundle 2 batang."""

    @staticmethod
    def _env(zone, rows):
        import pandas as pd

        base = {"elem": 1, "part": "I", "zone": zone, "A_prov": 0.0, "status": "OK"}
        return pd.DataFrame([{**base, **r} for r in rows])

    def test_stirrup_legs_label(self):
        from kft_calc.modules.box_girder.batch_figures import fig_zone

        env = self._env("stirrup", [
            {"station": 0.0, "A_req": 200, "A_prov": 284, "demand": 0.7,
             "D": 19, "s": 150, "n": 2, "bundle": 1},
            {"station": 5.0, "A_req": 700, "A_prov": 804, "demand": 0.9,
             "D": 32, "s": 150, "n": 4, "bundle": 1},
        ])
        svg = fig_zone(env, "stirrup", "spacing")
        assert "2D19" in svg and "4D32" in svg  # n kaki per web x D
        assert "kaki/web" not in svg
        svg_s = fig_zone(env, "stirrup", "diameter")
        assert "150 (2D19)" in svg_s

    def test_bundle_label_and_marker(self):
        from kft_calc.modules.box_girder.batch_figures import fig_zone

        env = self._env("web_left", [
            {"station": 0.0, "A_req": 9000, "A_prov": 9800, "demand": 0.9,
             "D": 32, "s": 150, "n": 12, "bundle": 1},
            {"station": 5.0, "A_req": 12000, "A_prov": 13000, "demand": 0.9,
             "D": 25, "s": 150, "n": 13, "bundle": 2},
        ])
        svg = fig_zone(env, "web_left", "spacing")
        assert "2D25" in svg and "bundle 2 batang" in svg
        assert "kaki/web" not in svg

    def test_vn_max_marker(self):
        from kft_calc.modules.box_girder.batch_figures import C_VN, fig_zone

        rows = [
            {"station": 0.0, "A_req": 200, "A_prov": 284, "demand": 0.7,
             "D": 19, "s": 150, "n": 2, "bundle": 1},
            {"station": 5.0, "A_req": 1500, "A_prov": 804, "demand": 1.5,
             "D": 32, "s": 150, "n": 2, "bundle": 1,
             "status": "V_n,maks terlampaui - perbesar penampang"},
        ]
        svg = fig_zone(self._env("stirrup", rows), "stirrup", "spacing")
        assert C_VN in svg and "perbesar penampang" in svg
        ok = fig_zone(self._env("stirrup", rows[:1]), "stirrup", "spacing")
        assert C_VN not in ok

    def test_bad_reason_listed(self):
        """Penanda ungu disertai keterangan penyebab dan station-nya."""
        from kft_calc.modules.box_girder.batch_figures import fig_zone

        rows = [
            {"station": 0.0, "A_req": 9000, "A_prov": 9800, "demand": 0.9,
             "D": 32, "s": 150, "n": 12, "bundle": 1},
            {"station": 21.5, "A_req": 71729, "A_prov": 84547, "demand": 71729,
             "D": 29, "s": 100, "n": 64, "bundle": 2, "status": "spasi < minimum"},
        ]
        svg = fig_zone(self._env("bot", rows), "bot", "spacing")
        assert "Tidak OK - spasi &lt; minimum" in svg or             "Tidak OK - spasi < minimum" in svg
        assert "luas cukup" in svg and "Sta 21.5" in svg
        ok = fig_zone(self._env("bot", rows[:1]), "bot", "spacing")
        assert "Tidak OK" not in ok


# ─── OUTPUT LENGKAP DAN SPAGHETTI ───────────────────────────────────────────


def test_full_output_excel(data):
    import io

    import pandas as pd

    from kft_calc.modules.box_girder.batch import verify_installed
    from kft_calc.modules.box_girder.batch_full import SHEETS, full_excel

    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings(bar_mode="spacing"))
    n_runs = len(res.runs)
    assert len(res.full["Input"]) == n_runs
    assert len(res.full["Cek"]) > n_runs  # banyak pemeriksaan per run
    row = res.full["Lentur"][0]
    assert {"Station", "Kombinasi", "M_u (kN·m)", "M_r (kN·m)", "c (mm)"} <= set(row)
    assert all(not isinstance(v, (list, dict)) for v in row.values())
    # nilai sama dengan output run
    first = res.runs.iloc[0]
    kap = res.full["Kapasitas"][0]
    assert kap["phi_V_n (kN)"] == pytest.approx(first.phi_V_n)

    xl = pd.ExcelFile(io.BytesIO(full_excel(res)))
    assert xl.sheet_names[0] == "Keterangan"
    assert not any(s.startswith("Terpasang") for s in xl.sheet_names)
    assert len(pd.read_excel(xl, "Input")) == n_runs

    res.installed = verify_installed(res, forces, fcpe)
    assert len(res.installed_full["Input"]) == n_runs
    names = pd.ExcelFile(io.BytesIO(full_excel(res))).sheet_names
    assert "Terpasang - Kapasitas" in names
    assert set(SHEETS) - {"Kompatibilitas regangan"} <= set(names) | {"Tendon"}


def test_full_output_segmental(data):
    from kft_calc.modules.box_girder.core import SegmentType, ShearProcedure

    secs, forces, fcpe = data
    st = BatchSettings(segment_type=SegmentType.SEGMENTAL_CIP,
                       shear_procedure=ShearProcedure.SEGMENTAL)
    res = run_batch(secs, forces, fcpe, st)
    g = res.full["Geser"][0]
    assert g["prosedur"].startswith("segmental") and "K" in g


def test_spaghetti_figures(data):
    from kft_calc.modules.box_girder.batch_spaghetti import (
        build_spaghetti_figures,
        build_zone_spaghetti,
    )

    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings(bar_mode="spacing"))
    cap = build_spaghetti_figures(res.runs, "design")
    assert set(cap) == {"M", "V", "T"}
    zones = build_zone_spaghetti(res.detail, res.envelope)
    assert zones
    for svg in [*cap.values(), *zones.values()]:  # aman untuk Typst bytes("...")
        assert svg.startswith("<svg") and '"' not in svg and "\n" not in svg
    assert build_spaghetti_figures(None) == {}
    # PDF ringkasan memuat bagian spaghetti
    from kft_calc import OutputFormat
    from kft_calc.modules.box_girder.batch_output import default_header, summary_pdf

    typ = summary_pdf(res, default_header(), OutputFormat.TYP).decode()
    assert "Spaghetti Kebutuhan Tulangan" in typ and "Spaghetti Gaya Terfaktor" in typ
    assert "Rasio Gaya terhadap Tahanan" in typ


def test_spaghetti_marks_every_failing_run(monkeypatch):
    """Tahanan berbeda tiap kombinasi: penanda di setiap run gagal, bukan hanya
    kombinasi penentu per station; run di atas garis penentu tapi OK tidak."""
    import pandas as pd

    from kft_calc.modules.box_girder import batch_spaghetti as bs

    runs = pd.DataFrame({
        "station": [0.0, 0.0, 0.0, 5.0, 5.0],
        "load": ["K1", "K2", "E1", "K1", "E1"],
        # Sta 0: K2 gagal (rasio 1.2), E1 gagal (rasio 1.5, penentu),
        # K1 di atas tahanan penentu (60 > 40) tapi OK terhadap tahanannya (100)
        "T_u": [60.0, 36.0, 60.0, 10.0, 30.0],
        "phi_T_n": [100.0, 30.0, 40.0, 50.0, 0.0],
        "T_lim": [5.0, 5.0, 5.0, 5.0, 50.0],  # Sta 5 E1: torsi diabaikan
    })
    captured = {}

    def grab(fig):
        captured["fig"] = fig
        return ""

    monkeypatch.setattr(bs, "_to_svg", grab)
    bs.fig_spaghetti(runs, "T", "installed")
    ax = captured["fig"].axes[0]
    from matplotlib.collections import PathCollection

    def marks(label):
        return sorted(tuple(p) for c in ax.collections
                      if isinstance(c, PathCollection) and c.get_label() == label
                      for p in c.get_offsets().tolist())

    # lingkaran ungu di gaya, silang hitam di tahanan kombinasi yang sama
    assert marks("_kritis_gaya") == [(0.0, 36.0), (0.0, 60.0)]
    assert marks("_kritis_tahanan") == [(0.0, 30.0), (0.0, 40.0)]
    # tahanan maks/min antar kombinasi (merah) dan kombinasi penentu (hitam)
    reds = [ln for ln in ax.lines if ln.get_color() == bs.C_CAP]
    assert len(reds) == 2 and reds[1].get_linestyle() == "--"
    assert reds[0].get_ydata()[0] == 100.0 and reds[1].get_ydata()[0] == 30.0
    bs.plt.close(captured["fig"])


def test_ratio_figure_uses_own_capacity(monkeypatch):
    """Rasio tiap run terhadap tahanannya sendiri; tahanan nol -> di atas skala;
    torsi yang boleh diabaikan -> 0."""
    import math

    import pandas as pd
    from matplotlib.collections import PathCollection

    from kft_calc.modules.box_girder import batch_spaghetti as bs

    runs = pd.DataFrame({
        "station": [0.0, 0.0, 5.0, 5.0],
        "load": ["K1", "E1", "K1", "E1"],
        "T_u": [60.0, 60.0, 10.0, 30.0],
        "phi_T_n": [100.0, 40.0, 50.0, 0.0],
        "T_lim": [5.0, 5.0, 50.0, 5.0],
    })
    ratio = bs.demand_ratio(runs, "T")
    assert ratio.tolist() == [0.6, 1.5, 0.0, math.inf]
    top = bs.ratio_ylim(ratio)
    assert top == 1.75

    captured = {}

    def grab(fig):
        captured["fig"] = fig
        return ""

    monkeypatch.setattr(bs, "_to_svg", grab)
    bs.fig_ratio(runs, "T", "installed")
    ax = captured["fig"].axes[0]
    marks = sorted(tuple(p) for c in ax.collections
                   if isinstance(c, PathCollection) for p in c.get_offsets().tolist())
    assert marks == [(0.0, 1.5), (5.0, top)]
    assert ax.get_ylim() == (0.0, top)
    bs.plt.close(captured["fig"])
    assert bs.build_ratio_figures(None) == {}


def test_section_force_table_and_samples(data):
    """Tabel gaya penentu per section, penggabungan kriteria, ZIP dengan daftar isi."""
    import zipfile

    from kft_calc.modules.box_girder.batch_output import (
        CRITERIA,
        default_header,
        reports_zip,
        sample_cases,
        section_force_table,
        to_excel,
    )
    from kft_calc.modules.box_girder.batch_spaghetti import demand_ratio

    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings(bar_mode="spacing"))
    tb = section_force_table(res, res.runs)
    assert len(tb) == len(res.sections)
    j2 = tb[tb.Part == "J[2]"].iloc[0]
    # J[2]: hanya momen positif; K1 = 30 000 > K2 = 25 000; |V| dan |T| terbesar K2
    assert j2["Komb. M_u+"] == "K1" and j2["M_u+ maks (kN·m)"] == pytest.approx(30000)
    assert j2["Komb. M_u−"] == "" and pd.isna(j2["M_u− maks (kN·m)"])
    assert j2["Komb. V_u"] == "K2" and j2["V_u maks (kN)"] == pytest.approx(4000)
    assert j2["Komb. T_u"] == "K2" and j2["T_u maks (kN·m)"] == pytest.approx(3000)
    i2 = tb[tb.Part == "I[2]"].iloc[0]
    assert i2["Komb. M_u−"] == "K2" and i2["M_u− maks (kN·m)"] == pytest.approx(-9000)
    # rasio = rasio terbesar terhadap tahanan sendiri
    runs = res.runs[(res.runs.elem == 1) & (res.runs.part == "J[2]")]
    assert j2["Rasio V"] == pytest.approx(demand_ratio(runs, "V").max(), abs=1e-3)

    cases = sample_cases(j2.to_dict(), list(CRITERIA))
    loads = [ld for _, ld, _ in cases]
    assert sorted(loads) == sorted(set(loads))  # kombinasi unik
    why = dict((ld, w) for _, ld, w in cases)
    assert "M_u+ maks" in why["K1"] and "V_u maks" in why["K2"]
    assert all(k == (1, "J[2]") for k, _, _ in cases)

    z, errs = reports_zip([cases[0][:2]], res, forces, fcpe, default_header(),
                          reasons=[cases[0][2]])
    assert not errs
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        idx = zf.read("daftar_isi.csv").decode("utf-8-sig")
    assert cases[0][1] in idx and cases[0][2].split(",")[0] in idx

    xl = pd.ExcelFile(io.BytesIO(to_excel(res)))
    assert "Gaya penentu" in xl.sheet_names


def test_moment_spaghetti_inverted_axis(monkeypatch):
    """Gaya grafik referensi: sumbu momen dibalik (momen negatif di atas)."""
    import pandas as pd

    from kft_calc.modules.box_girder import batch_spaghetti as bs

    runs = pd.DataFrame({
        "station": [0.0, 0.0, 5.0, 5.0], "load": ["K1", "K2", "K1", "K2"],
        "M_u": [-500.0, 300.0, -200.0, 400.0],
        "phi_M_n": [-900.0, 800.0, -900.0, 800.0], "N_u": 0.0,
    })
    captured = {}
    monkeypatch.setattr(bs, "_to_svg", lambda fig: captured.setdefault("f", fig) and "")
    bs.fig_spaghetti(runs, "M")
    ax = captured["f"].axes[0]
    lo, hi = ax.get_ylim()
    assert lo > hi  # dibalik
    assert ax.xaxis.get_minor_locator().__class__.__name__ == "AutoMinorLocator"
    bs.plt.close(captured["f"])
    captured.clear()
    bs.fig_spaghetti(runs.assign(V_u=100.0, phi_V_n=200.0), "V")
    lo, hi = captured["f"].axes[0].get_ylim()
    assert lo < hi
    bs.plt.close(captured["f"])


def test_capacity_plot_moment_both_signs():
    """Station dengan momen positif dan negatif: kedua kombinasi penentu
    digambar (bukan hanya yang rasionya terbesar), garis terputus di station
    tanpa momen bertanda itu."""
    import re

    import pandas as pd

    from kft_calc.modules.box_girder.batch_figures import fig_capacity

    runs = pd.DataFrame({
        "station": [0.0, 0.0, 5.0, 5.0, 10.0],
        "load": ["K1", "E1", "K1", "E1", "K1"],
        # Sta 0/5: M+ (rasio 0.5) dan M- (rasio 0.9); Sta 10: hanya M-
        "M_u": [500.0, -450.0, 600.0, -400.0, -300.0],
        "phi_M_n": [1000.0, -500.0, 1000.0, -500.0, -500.0],
    })
    svg = fig_capacity(runs, "M")
    # titik gaya (r=2) di kelima pasangan station-tanda: 2 + 2 + 1
    assert len(re.findall(r"<circle[^>]*r='2.0' fill='#000080'", svg)) == 5
    assert "dicari terpisah" in svg


# ─── LEMBAR GAMBAR ──────────────────────────────────────────────────────────


def test_drawing_sheets(data):
    """Satu lembar A4 landscape per plot batch, bernomor dan berkop."""
    from kft_calc import OutputFormat
    from kft_calc.modules.box_girder.batch_figures import build_batch_figures
    from kft_calc.modules.box_girder.batch_sheets import (
        SHEET_DEFAULTS,
        sheets_context,
        sheets_pdf,
    )
    from kft_calc.modules.box_girder.batch_spaghetti import build_zone_spaghetti

    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings())
    hdr = {"project": "Proyek Uji_#1", "drawing_prefix": "BX"}
    ctx = sheets_context(res, hdr)
    stations = [s.station for s in res.sections]
    n_zone = len(build_batch_figures(res.envelope, "spacing", stations))
    n_spag = len(build_zone_spaghetti(res.detail, res.envelope, stations))
    assert ctx["n_sheets"] == len(ctx["sheets"]) == n_zone + n_spag + 3 * 3
    assert [s["number"] for s in ctx["sheets"][:2]] == ["BX-01", "BX-02"]
    assert ctx["status_text"] == SHEET_DEFAULTS["status_text"]
    typ = sheets_pdf(res, hdr, fmt=OutputFormat.TYP).decode()
    assert "flipped: true" in typ and "Proyek Uji_#1" in typ
    assert f"1 / {ctx['n_sheets']}" in typ and "PRELIMINARY" not in typ
    assert ctx["status_text"] == "" and "#lab[Revisi]" in typ
    typ2 = sheets_pdf(res, {**hdr, "status_text": "UNTUK DIPERIKSA"},
                      fmt=OutputFormat.TYP).decode()
    assert "UNTUK DIPERIKSA" in typ2
    assert sheets_pdf(res, hdr)[:4] == b"%PDF"


def test_sheet_bad_rows():
    """Daftar tidak OK: status envelope bagian dan run dengan gaya > tahanan."""
    from kft_calc.modules.box_girder.batch_sheets import cap_bad_rows, zone_bad_rows

    env = pd.DataFrame([
        {"station": 21.5, "elem": 1009, "part": "J", "zone": "bot",
         "status": "spasi < minimum", "load": "C1"},
        {"station": 26.5, "elem": 1010, "part": "I", "zone": "bot",
         "status": "OK", "load": "C1"},
        {"station": 21.5, "elem": 1009, "part": "J", "zone": "web_left",
         "status": "tidak perlu", "load": ""},
    ])
    rows = zone_bad_rows(env, "bot")
    assert rows == [{"sta": "21.5", "section": "1009 J", "load": "C1",
                     "status": "spasi < minimum"}]
    assert zone_bad_rows(env, "web_left") == []
    runs = pd.DataFrame([
        {"station": 72.0, "elem": 1023, "part": "I", "load": "A", "V_u": 90.0,
         "phi_V_n": 60.0},
        {"station": 72.0, "elem": 1023, "part": "I", "load": "B", "V_u": 120.0,
         "phi_V_n": 60.0},
        {"station": 80.0, "elem": 1030, "part": "I", "load": "A", "V_u": 50.0,
         "phi_V_n": 60.0},
    ])
    bad = cap_bad_rows(runs, "V")
    assert len(bad) == 1 and bad[0]["load"] == "B"
    assert bad[0]["status"] == "V_u > φV_n (2.00)"


def test_batch_ui_drawing_sheets(data, monkeypatch):
    """Halaman batch: kop dari isian expander dipakai di PDF lembar gambar."""
    from streamlit.testing.v1 import AppTest

    from kft_calc.modules.box_girder import batch_ui

    seen = {}
    real = batch_ui.sheets_pdf

    def spy(res, header, basis="design", **kw):
        seen.update(header, basis=basis)
        return real(res, header, basis=basis, **kw)

    monkeypatch.setattr(batch_ui, "sheets_pdf", spy)
    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings())
    at = AppTest.from_file("kft_calc/modules/box_girder/ui.py", default_timeout=120)
    at.session_state["page"] = "Batch semua section"
    at.session_state[batch_ui.KEY] = {"res": res, "forces": forces, "fcpe": fcpe}
    at.run()
    assert not at.exception
    at.text_input(key="b_sh_project").set_value("Jembatan Uji").run()
    at.text_input(key="b_sh_status").set_value("UNTUK DIPERIKSA").run()
    btn = next(b for b in at.button if b.label == "Siapkan PDF lembar gambar")
    btn.click().run()
    assert not at.exception
    basis, pdf = at.session_state["b_sheets_pdf"]
    assert basis == "design" and pdf[:4] == b"%PDF"
    assert seen["project"] == "Jembatan Uji"
    assert seen["status_text"] == "UNTUK DIPERIKSA"


def test_station_minor_tick_labels(monkeypatch):
    """Sumbu station: label tick minor (abu, kecil) di SVG dan matplotlib."""
    from kft_calc.modules.box_girder import batch_spaghetti as bs
    from kft_calc.modules.box_girder.batch_figures import C_MINOR_LABEL, fig_zone

    env = pd.DataFrame([
        {"station": float(x), "elem": 1, "part": "I", "zone": "bot",
         "A_req": 1000.0, "A_prov": 1200.0, "demand": 1000.0, "D": 16.0,
         "s": 100.0, "n": 10, "bundle": 1, "status": "OK"}
        for x in range(0, 271, 5)])
    svg = fig_zone(env, "bot", "spacing")
    assert C_MINOR_LABEL in svg and ">10<" in svg and ">50<" in svg

    seen = {}

    def grab(fig):
        ax = fig.axes[0]
        fig.canvas.draw()
        seen["minor"] = [t.get_text() for t in ax.get_xticklabels(minor=True)]
        bs.plt.close(fig)
        return ""

    monkeypatch.setattr(bs, "_to_svg", grab)
    runs = pd.DataFrame([
        {"station": float(x), "elem": 1, "part": "I", "load": "K1",
         "M_u": 100.0, "phi_M_n": 200.0, "V_u": 1.0, "phi_V_n": 2.0,
         "T_u": 1.0, "phi_T_n": 2.0, "T_lim": 0.0}
        for x in range(0, 271, 5)])
    bs.fig_ratio(runs, "M")
    assert "10" in seen["minor"] and "50" not in seen["minor"]


def test_batch_ui_downloads_on_demand(data, monkeypatch):
    """Excel/PDF ringkasan tidak dibangun di setiap rerun, hanya saat diminta."""
    from streamlit.testing.v1 import AppTest

    from kft_calc.modules.box_girder import batch_ui

    calls = {"xlsx": 0, "pdf": 0}
    real_x, real_p = batch_ui.to_excel, batch_ui.summary_pdf

    def xlsx(res):
        calls["xlsx"] += 1
        return real_x(res)

    def pdf(res, header, **kw):
        calls["pdf"] += 1
        return real_p(res, header, **kw)

    monkeypatch.setattr(batch_ui, "to_excel", xlsx)
    monkeypatch.setattr(batch_ui, "summary_pdf", pdf)
    secs, forces, fcpe = data
    res = run_batch(secs, forces, fcpe, BatchSettings())
    at = AppTest.from_file("kft_calc/modules/box_girder/ui.py", default_timeout=120)
    at.session_state["page"] = "Batch semua section"
    at.session_state[batch_ui.KEY] = {"res": res, "forces": forces, "fcpe": fcpe}
    at.run()
    at.radio(key="b_zone_kind").set_value("spaghetti").run()
    assert not at.exception and calls == {"xlsx": 0, "pdf": 0}
    next(b for b in at.button if b.label == "Siapkan Excel ringkasan").click().run()
    next(b for b in at.button if b.label == "Siapkan PDF ringkasan").click().run()
    assert not at.exception and calls == {"xlsx": 1, "pdf": 1}
    assert at.session_state["b_xlsx"][:2] == b"PK"
    assert at.session_state["b_sum_pdf"][1][:4] == b"%PDF"
    at.run()  # unduhan tersimpan, tidak dibangun ulang
    assert calls == {"xlsx": 1, "pdf": 1}
