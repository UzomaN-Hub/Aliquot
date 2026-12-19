"""Uploaded pictures, rebuilt from their pixels (decision 068).

A file can start with a real PNG or JPEG header and still carry anything after it: a
script, an archive, malware (a "polyglot"). Checking the first bytes isn't enough, so
every uploaded picture is:
1. checked by its first bytes (PNG or JPEG only; never trusted by name or type);
2. measured before decoding: more than MAX_PIXELS is refused ("image bombs" are tiny
   files that expand to billions of pixels to exhaust memory);
3. verified and fully decoded by Pillow: broken or fake images are refused;
4. turned upright, shrunk to at most `max_side` pixels, and saved as a NEW file from
   the pixels alone. Nothing else survives: no metadata, no camera GPS location, no
   comments or text chunks, no colour profile, no extra frames, no trailing bytes.

Only the rebuilt file is ever stored or served.
"""

import io
import warnings
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError

Kind = Literal["png", "jpg"]
MAX_PIXELS = 40_000_000  # e.g. 8000 by 5000: far above any logo or background photo
_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8\xff"


def kind_of(data: bytes, what: str) -> Kind:
    """PNG or JPEG only, judged by the file's first bytes, never its name. SVG is
    refused: an SVG can carry script."""
    if data.startswith(_PNG):
        return "png"
    if data.startswith(_JPEG):
        return "jpg"
    raise AppError(422, f"{what}_type", f"Upload the {what} as a PNG or JPEG image.", what)


def _unreadable(what: str) -> AppError:
    return AppError(
        422,
        f"{what}_unreadable",
        f"That {what} couldn't be read as a picture. Save it again as PNG or JPEG and retry.",
        what,
    )


def rebuild(data: bytes, what: str, max_side: int) -> tuple[bytes, Kind]:
    """The picture saved afresh from its pixels, and its kind. CPU work: call it
    through `asyncio.to_thread`."""
    kind = kind_of(data, what)
    pillow_format = "PNG" if kind == "png" else "JPEG"
    try:
        with warnings.catch_warnings():
            # Pillow only warns between its limit and twice it; treat that as refusal.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[pillow_format]) as probe:
                if probe.width * probe.height > MAX_PIXELS:
                    raise AppError(
                        422,
                        f"{what}_too_many_pixels",
                        f"That {what} is too large in pixels. Use one under 8000 by 5000.",
                        what,
                    )
                probe.verify()  # the file's own structure and checksums
            with Image.open(io.BytesIO(data), formats=[pillow_format]) as opened:
                opened.load()  # decode every pixel: a fake or truncated file fails here
                picture = ImageOps.exif_transpose(opened)  # upright, as the camera meant
            picture.thumbnail((max_side, max_side))
            out = io.BytesIO()
            if kind == "png":
                if picture.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                    picture = picture.convert("RGBA")
                picture.save(out, "PNG", optimize=True)  # no text chunks passed on
            else:
                picture.convert("RGB").save(out, "JPEG", quality=88, optimize=True)  # no EXIF
    except AppError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        ValueError,
    ):
        raise _unreadable(what) from None
    return out.getvalue(), kind
