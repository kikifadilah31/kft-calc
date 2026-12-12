"""Tes perintah tunggal `kft-calc` dan peluncur UI (tanpa menyalakan server)."""

import sys

import pytest
from typer.testing import CliRunner

from kft_calc.cli import app
from kft_calc.launcher import UI_MODULES, ui_command, ui_script

runner = CliRunner()


def test_ui_scripts_exist():
    for module in UI_MODULES:
        assert ui_script(module).is_file()


@pytest.mark.parametrize("module, folder", [
    ("box-girder", "box_girder"), ("punching-shear", "punching_shear"),
    ("confinement", "confinement")])
def test_ui_command_nicegui(module, folder):
    """Semua modul: aplikasi NiceGUI, jendela desktop kecuali --browser."""
    mod = [sys.executable, "-m", f"kft_calc.modules.{folder}.ui"]
    assert ui_command(module) == mod
    assert ui_command(module, port=8600, browser=True) == [
        *mod, "--browser", "--port", "8600"]
    with pytest.raises(ValueError):
        ui_command("tidak-ada")


def test_cli_help_lists_commands():
    out = runner.invoke(app, ["--help"]).output
    for word in ("ui", "confinement", "punching-shear", "version"):
        assert word in out


def test_cli_version_and_unknown_module():
    assert runner.invoke(app, ["version"]).output.startswith("kft-calc ")
    res = runner.invoke(app, ["ui", "tidak-ada"])
    assert res.exit_code == 2 and "Modul tidak dikenal" in res.output


def test_cli_ui_calls_launcher(monkeypatch):
    called = {}

    def fake(module, port, browser=False):
        called.update(module=module, port=port, browser=browser)
        return 0

    monkeypatch.setattr("kft_calc.cli.launch_ui", fake)
    res = runner.invoke(app, ["ui", "punching-shear", "--port", "8700"])
    assert res.exit_code == 0 and called == {"module": "punching-shear",
                                             "port": 8700, "browser": False}
    res = runner.invoke(app, ["ui", "box-girder", "--browser"])
    assert res.exit_code == 0 and called["browser"] is True


def test_cli_subcommands_forward_to_module_cli():
    out = runner.invoke(app, ["confinement", "--help"]).output
    assert "calculate" in out and "batch" in out
