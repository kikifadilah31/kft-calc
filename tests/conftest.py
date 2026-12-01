"""
Shared pytest fixtures untuk seluruh modul kft-calc.
"""

import pytest

from kft_calc.modules.confinement.core import ConfinementInput


@pytest.fixture
def confinement_reference_input() -> ConfinementInput:
    """Input referensi dari confinement.typ (terverifikasi)."""
    return ConfinementInput(
        fc=30.0,
        fyh=420.0,
        D=1500.0,
        cover=50.0,
        d_sp=22.0,
    )
