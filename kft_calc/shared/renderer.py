"""
Shared report rendering pipeline: Jinja2 -> Typst -> PDF/TYP.

Modul ini menyediakan fungsi rendering yang digunakan oleh semua modul
perhitungan. Setiap modul tidak perlu mengimplementasi logika rendering
sendiri -- cukup panggil `render_report()` dengan path template dan context.
"""

import logging
import tempfile
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from kft_calc import BASE_TEMPLATE, LOGO_PATH, OutputFormat

logger = logging.getLogger(__name__)


def render_report(
    template_path: Path,
    context: dict,
    output_format: OutputFormat = OutputFormat.PDF,
) -> bytes:
    """
    Render template Jinja2+Typst menjadi PDF bytes atau Typst source.

    Pipeline:
        1. Inject path aset bersama (logo, base template) ke context
        2. Render template Jinja2 dengan context -> Typst source string
        3. Jika format PDF: tulis ke file temp, compile -> PDF bytes
        4. Jika format TYP: return Typst source sebagai UTF-8 bytes

    Args:
        template_path: Path absolut ke file report.typ modul.
        context: Dict berisi semua variabel untuk Jinja2
                 (gabungan input, output, dan header info).
        output_format: PDF (default) atau TYP.

    Returns:
        bytes: PDF bytes jika format PDF,
               atau UTF-8 encoded Typst source jika TYP.

    Raises:
        FileNotFoundError: Jika template_path tidak ditemukan.
    """
    # Inject shared asset paths (konversi ke forward slash untuk Typst)
    context["base_template_path"] = str(BASE_TEMPLATE).replace("\\", "/")
    context["logo_path"] = str(LOGO_PATH).replace("\\", "/")
    # Logo opsional: dipakai hanya bila file ada di folder assets (nama relatif
    # terhadap root Typst = folder assets); tanpa file, kotak logo dikosongkan.
    context["logo_typ"] = f'"{LOGO_PATH.name}"' if LOGO_PATH.exists() else "none"

    # Render Jinja2 template
    env = Environment(
        loader=FileSystemLoader(str(template_path.parent)),
        keep_trailing_newline=True,
    )
    rendered_typ = env.get_template(template_path.name).render(context)

    logger.debug("Typst source rendered successfully (%d chars)", len(rendered_typ))

    if output_format == OutputFormat.TYP:
        return rendered_typ.encode("utf-8")

    # Compile Typst -> PDF via temp file
    # typst.compile() expects a file path, not a source string.
    # Temp file ditempatkan di direktori assets agar #import path resolve.
    import typst

    assets_dir = BASE_TEMPLATE.parent
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".typ",
        dir=str(assets_dir),
        delete=False,
        encoding="utf-8",
    ) as tmp:
        tmp.write(rendered_typ)
        tmp_path = Path(tmp.name)

    try:
        pdf_bytes = typst.compile(
            str(tmp_path),
            root=str(assets_dir),
        )
        logger.debug("PDF compiled successfully (%d bytes)", len(pdf_bytes))
        return pdf_bytes
    finally:
        # Bersihkan temp file
        tmp_path.unlink(missing_ok=True)
