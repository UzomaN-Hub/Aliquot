"""HTML → PDF for result reports (decision 041).

Jinja2 fills the template (autoescaped: a name or clinical note can never inject
markup); WeasyPrint lays it out as A4 pages. WeasyPrint needs the Pango text
libraries, which the Linux image has (Dockerfile) and a Windows laptop doesn't, so it
is imported only when a PDF is actually made.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

HERE = Path(__file__).parent
FONTS = HERE / "fonts"

# Our fonts have the Greek mu (U+03BC) but not the micro sign (U+00B5) used in units
# such as µmol/L. They look the same; printing the one the font has avoids a fallback
# glyph in the middle of a unit.
_PRINTABLE = str.maketrans({"µ": "μ"})


def printable(text: str) -> str:
    return text.translate(_PRINTABLE)


# Superscript digits (the 9 in 10⁹ per litre) are missing from our fonts too. On paper they
# are set as real superscripts of ordinary digits, so the whole unit is in our font.
SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_SUPER_TO_DIGIT = {ord(c): str(i) for i, c in enumerate(SUPERSCRIPTS)}


def unit_html(text: str) -> Markup:
    """A unit, escaped, with each run of superscript digits as <sup>…</sup>."""
    out: list[str] = []
    run = ""
    for char in text:
        if char in SUPERSCRIPTS:
            run += char.translate(_SUPER_TO_DIGIT)
            continue
        if run:
            out.append(f"<sup>{run}</sup>")
            run = ""
        out.append(str(escape(char)))
    if run:
        out.append(f"<sup>{run}</sup>")
    return Markup("".join(out))  # noqa: S704 - every character above was escaped


@lru_cache
def _environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["unit"] = unit_html
    return env


def render_html(context: dict[str, Any], template: str = "report.html") -> str:
    """report.html for Chemical Pathology and Haematology, micro_report.html for
    Microbiology (decision 059); both extend _base.html."""
    return _environment().get_template(template).render(**context)


class PdfEngineMissing(RuntimeError):
    """WeasyPrint's system libraries aren't installed (e.g. on a Windows laptop)."""


def html_to_pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML
        from weasyprint.text.fonts import FontConfiguration
    except OSError as error:
        raise PdfEngineMissing("PDF engine not available on this computer") from error
    fonts = FontConfiguration()
    pdf: bytes = HTML(string=html, base_url=str(HERE)).write_pdf(font_config=fonts)
    return pdf


def engine_available() -> bool:
    try:
        import weasyprint  # noqa: F401
    except OSError:
        return False
    return True
