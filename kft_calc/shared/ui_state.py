"""
Simpan dan muat input UI (file .json) untuk revisi perhitungan.

Konvensi:
    - setiap widget input memakai key berawalan `in_` dan nilai awalnya diisi
      lewat `keyed()` (tanpa argumen value/index di widget), sehingga nilai dari
      file bisa ditulis ke session_state tanpa peringatan Streamlit;
    - file menyimpan status widget (termasuk checkbox input manual), bukan model
      input perhitungan; key yang tidak dikenal diabaikan dan key yang tidak ada
      memakai nilai bawaan, sehingga file lama tetap bisa dimuat.

Tidak ada kalkulasi rekayasa di sini.
"""

import json
import re
from collections.abc import Callable
from datetime import datetime
from enum import Enum
from typing import Any

PREFIX = "in_"
FORMAT_ID = "kft_calc_input"
FORMAT_VERSION = 1

_MSG = "_io_msg"
_VER = "_io_ver"


def keyed(st, key: str, default: Any) -> str:
    """Isi nilai awal widget `key` bila belum ada; kembalikan key untuk widget."""
    if key not in st.session_state:
        st.session_state[key] = default
    return key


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
    """Semua nilai widget input (key berawalan `in_`) dari session_state."""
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
    """Tulis nilai ke session_state; key di luar `known` dicatat dan diabaikan."""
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


def save_load_panel(st, module: str, *, stem: str,
                    enum_keys: dict[str, type[Enum]] | None = None,
                    known: set[str] | None = None,
                    extra: dict | None = None,
                    apply_extra: Callable[[dict], None] | None = None,
                    result_key: str | None = None,
                    help_save: str = "", help_load: str = "") -> None:
    """Expander simpan/muat input. Dipanggil setelah semua widget input dibuat
    (agar file berisi nilai terbaru); letakkan di wadah di atas halaman."""

    def _on_upload() -> None:
        up = st.session_state.get(f"_io_up_{st.session_state.get(_VER, 0)}")
        if up is None:
            return
        try:
            values, ext, notes = load_inputs(up.getvalue(), module, enum_keys)
        except ValueError as e:
            st.session_state[_MSG] = ("error", str(e))
            return
        notes += apply_inputs(st.session_state, values, known)
        if apply_extra is not None:
            apply_extra(ext)
        if result_key:
            st.session_state.pop(result_key, None)
        st.session_state[_VER] = st.session_state.get(_VER, 0) + 1
        text = f"Input dimuat dari **{up.name}** ({len(values)} nilai)."
        if notes:
            text += " Catatan: " + "; ".join(notes)
        st.session_state[_MSG] = ("success", text)

    with st.expander("💾 Simpan / muat input"):
        c1, c2 = st.columns(2)
        c1.download_button(
            "⬇️ Simpan input (.json)",
            data=dump_inputs(st.session_state, module, extra),
            file_name=f"{stem}_input.json", mime="application/json",
            use_container_width=True, help=help_save,
        )
        c2.file_uploader(
            "Muat input (.json)", type="json",
            key=f"_io_up_{st.session_state.get(_VER, 0)}",
            on_change=_on_upload, help=help_load,
        )
        msg = st.session_state.pop(_MSG, None)
        if msg:
            getattr(st, msg[0])(msg[1])
