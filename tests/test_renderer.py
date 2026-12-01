"""
Tes pipeline render bersama: laporan tetap terbentuk dengan atau tanpa file logo
(logo tidak ikut didistribusikan di repo publik).
"""

from pathlib import Path

import pytest

from kft_calc import OutputFormat
from kft_calc.modules.confinement.cli import REPORT_TEMPLATE, _build_report_context
from kft_calc.modules.confinement.core import ConfinementInput, calculate_metrics
from kft_calc.shared import renderer

HEADER = {"client": "Client", "project": "Project", "project_number": "0001",
          "job": "001", "date": "01/12/2026", "version": "V1", "engineer": "KFT",
          "checked_by": "AD", "reviewer": "AD"}


def _context() -> dict:
    inp = ConfinementInput(fc=30.0, fyh=420.0, D=1500.0, cover=50.0, d_sp=22.0)
    return _build_report_context(inp, calculate_metrics(inp), dict(HEADER))


@pytest.mark.parametrize("logo_exists", [True, False])
def test_report_with_and_without_logo(monkeypatch, tmp_path, logo_exists):
    if not logo_exists:
        monkeypatch.setattr(renderer, "LOGO_PATH", tmp_path / "tidak_ada.png")
    elif not renderer.LOGO_PATH.exists():
        pytest.skip("logo tidak tersedia di checkout ini")
    typ = renderer.render_report(REPORT_TEMPLATE, _context(), OutputFormat.TYP).decode()
    expected = f'"{Path(renderer.LOGO_PATH).name}"' if logo_exists else "none"
    assert f"logo: {expected}," in typ
    pdf = renderer.render_report(REPORT_TEMPLATE, _context(), OutputFormat.PDF)
    assert pdf[:4] == b"%PDF"
