"""Tests for the shareable summary card renderer."""

from pathlib import Path

from PIL import ImageFont


FONTS_DIR = Path(__file__).resolve().parent.parent / "bot" / "assets" / "fonts"


def test_bundled_fonts_exist_and_load():
    regular = FONTS_DIR / "DejaVuSans.ttf"
    bold = FONTS_DIR / "DejaVuSans-Bold.ttf"
    assert regular.is_file(), f"missing {regular}"
    assert bold.is_file(), f"missing {bold}"
    # Pillow must be able to load them, and they must cover Cyrillic.
    font = ImageFont.truetype(str(regular), 40)
    assert font.getlength("Расходы") > 0


def test_qrcode_importable():
    import qrcode  # noqa: F401
