"""Uploaded pictures are rebuilt from their pixels (decision 068): whatever a file
hides beyond the picture itself is never stored."""

import io

import pytest
from PIL import Image, PngImagePlugin

from app.core import images
from app.core.errors import AppError


def _png(size: tuple[int, int] = (16, 16), mode: str = "RGB", **save: object) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, 0).save(out, "PNG", **save)
    return out.getvalue()


def _jpeg_with_gps() -> bytes:
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (6.0, 27.0, 0.0), 3: "E", 4: (3.0, 23.0, 0.0)}  # GPS
    exif[0x010F] = "PhoneMaker"  # camera make
    out = io.BytesIO()
    Image.new("RGB", (16, 16), (200, 30, 30)).save(out, "JPEG", exif=exif)
    return out.getvalue()


def _refused(data: bytes) -> str:
    with pytest.raises(AppError) as caught:
        images.rebuild(data, "logo", 1024)
    assert caught.value.status_code == 422
    return caught.value.code


def test_anything_hidden_after_a_real_picture_is_dropped() -> None:
    for payload in (
        b"<script>alert(document.cookie)</script>",
        b"PK\x03\x04" + b"malware.exe" + b"\x00" * 64,  # a zip archive glued on
    ):
        rebuilt, kind = images.rebuild(_png() + payload, "logo", 1024)
        assert kind == "png"
        assert payload not in rebuilt
        assert Image.open(io.BytesIO(rebuilt)).size == (16, 16)


def test_text_hidden_inside_the_picture_is_dropped() -> None:
    notes = PngImagePlugin.PngInfo()
    notes.add_text("Comment", "<?php system($_GET['c']); ?>")
    rebuilt, _ = images.rebuild(_png(pnginfo=notes), "logo", 1024)
    assert b"php" not in rebuilt and b"Comment" not in rebuilt


def test_camera_details_and_location_are_dropped() -> None:
    original = _jpeg_with_gps()
    assert b"PhoneMaker" in original
    rebuilt, kind = images.rebuild(original, "background", 2560)
    assert kind == "jpg"
    assert b"PhoneMaker" not in rebuilt and b"Exif" not in rebuilt


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"not really a picture" * 10, "logo_unreadable"),
        (b"\xff\xd8\xff" + b"\x00" * 200, "logo_unreadable"),
        (b"MZ\x90\x00 a Windows program", "logo_type"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>x()</script></svg>', "logo_type"),
    ],
)
def test_fakes_and_other_files_are_refused(data: bytes, code: str) -> None:
    assert _refused(data) == code


def test_a_cut_off_picture_is_refused() -> None:
    whole = _png((64, 64), mode="RGB")
    assert _refused(whole[: len(whole) // 2]) == "logo_unreadable"


def test_an_image_bomb_is_refused_before_it_is_decoded() -> None:
    # 10,000 by 5,000 black pixels compress to a few KB but would need 150 MB decoded.
    bomb = _png((10_000, 5_000), mode="1")
    assert len(bomb) < 100_000
    assert _refused(bomb) == "logo_too_many_pixels"


def test_big_pictures_are_shrunk_to_the_limit() -> None:
    rebuilt, _ = images.rebuild(_png((4000, 1000)), "background", 2560)
    assert Image.open(io.BytesIO(rebuilt)).size == (2560, 640)


def test_a_tiff_is_refused_before_pillow_opens_it() -> None:
    """GHSA-rr9w-vmjp-9cg9 (Pillow, crafted TIFF + ImageMath) can't reach us: a TIFF
    never gets past the first-bytes check, and Pillow decodes only PNG or JPEG."""
    out = io.BytesIO()
    Image.new("I", (4, 4), -(2**31)).save(out, "TIFF")  # mode I, INT32_MIN pixels
    tiff = out.getvalue()
    assert tiff[:2] in (b"II", b"MM")  # a real TIFF header
    assert _refused(tiff) == "logo_type"
    # Even a TIFF behind a PNG signature is never decoded as TIFF.
    assert _refused(images._PNG + tiff) == "logo_unreadable"
