"""Barcodes for sample labels (decision 033): Code 128, as an SVG data URI.

Code 128 carries letters, digits and dashes compactly and every lab scanner reads it.
The barcode holds only the sample's code (e.g. 261202-0001-CP1), never patient data.
"""

import base64
import io

import barcode
from barcode.writer import SVGWriter


def code128_svg(text: str) -> str:
    """An `data:image/svg+xml;base64,...` image of the barcode, without printed text
    (the label prints the code itself, larger and in the mono font)."""
    out = io.BytesIO()
    barcode.get("code128", text, writer=SVGWriter()).write(
        out,
        options={
            "write_text": False,
            "module_height": 8.0,
            "module_width": 0.25,
            "quiet_zone": 2.0,
        },
    )
    return "data:image/svg+xml;base64," + base64.b64encode(out.getvalue()).decode()
