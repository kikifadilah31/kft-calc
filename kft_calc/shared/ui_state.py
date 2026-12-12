"""
Simpan dan muat input UI (file .json) untuk revisi perhitungan.

Konvensi:
    - setiap isian UI disimpan di state (dict) dengan key berawalan `in_`;
    - file menyimpan status isian (termasuk checkbox input manual), bukan model
      input perhitungan; key yang tidak dikenal diabaikan dan key yang tidak ada
      memakai nilai bawaan, sehingga file lama (UI Streamlit) tetap bisa dimuat.

Tidak ada kalkulasi rekayasa di sini.
"""

import json
import re
from datetime import datetime
from enum import Enum
from typing import Any

PREFIX = "in_"
FORMAT_ID = "kft_calc_input"
FORMAT_VERSION = 1


def _jsonable(v: Any) -> Any:
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, (bool, int, float, str)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    try:  # numpy scalar
        return v.item()
    except AttributeError:
        return str(v)


def collect_inputs(state) -> dict[str, Any]:
    """Semua nilai widget input (key berawalan `in_`) dari state."""
    return {k: _jsonable(state[k]) for k in sorted(state.keys())
            if isinstance(k, str) and k.startswith(PREFIX)}


def _version() -> str:
    from kft_calc.cli import installed_version

    return installed_version()


def dump_inputs(state, module: str, extra: dict | None = None) -> bytes:
    """File .json berisi input UI modul `module`."""
    data = {
        FORMAT_ID: FORMAT_VERSION,
        "module": module,
        "version": _version(),
        "saved": datetime.now().isoformat(timespec="seconds"),
        "inputs": collect_inputs(state),
        "extra": _jsonable(extra or {}),
    }
    return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")


def load_inputs(raw: bytes | str, module: str,
                enum_keys: dict[str, type[Enum]] | None = None,
                ) -> tuple[dict[str, Any], dict, list[str]]:
    """Baca file input: (nilai widget, data tambahan, catatan).

    ValueError bila bukan file input kft-calc atau milik modul lain."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f"File bukan JSON yang valid: {e}") from e
    if not isinstance(data, dict) or FORMAT_ID not in data:
        raise ValueError("File ini bukan file input kft-calc.")
    if data.get(FORMAT_ID) != FORMAT_VERSION:
        raise ValueError(f"Format file input versi {data.get(FORMAT_ID)} "
                         "tidak dikenal.")
    if data.get("module") != module:
        raise ValueError(f"File ini input modul '{data.get('module')}', "
                         f"bukan '{module}'.")
    notes: list[str] = []
    out: dict[str, Any] = {}
    enum_keys = enum_keys or {}
    for k, v in (data.get("inputs") or {}).items():
        if not k.startswith(PREFIX):
            notes.append(f"{k}: bukan input, diabaikan")
            continue
        if k in enum_keys and v is not None:
            try:
                v = enum_keys[k](v)
            except ValueError:
                notes.append(f"{k}: nilai '{v}' tidak dikenal, diabaikan")
                continue
        out[k] = v
    return out, data.get("extra") or {}, notes


def apply_inputs(state, values: dict[str, Any],
                 known: set[str] | None = None) -> list[str]:
    """Tulis nilai ke state; key di luar `known` dicatat dan diabaikan."""
    notes = []
    for k, v in values.items():
        if known is not None and k not in known:
            notes.append(f"{k}: input tidak dikenal versi ini, diabaikan")
            continue
        old = state[k] if k in state else None
        if isinstance(old, float) and isinstance(v, int) and not isinstance(v, bool):
            v = float(v)
        state[k] = v
    return notes


def file_stem(*parts: str) -> str:
    """Nama file aman dari bagian-bagian (proyek, ID elemen, ...)."""
    s = "_".join(p for p in parts if p)
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-_") or "input"
