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


from decimal import Decimal  # noqa: E402

from bot.utils import summary_card as sc  # noqa: E402


def test_hex_to_rgb():
    assert sc._hex_to_rgb("#E57373") == (229, 115, 115)
    assert sc._hex_to_rgb("16181d") == (22, 24, 29)


def test_truncate_short_name_unchanged():
    assert sc._truncate("Продукты") == "Продукты"


def test_truncate_long_name_adds_ellipsis():
    out = sc._truncate("Очень длинное название категории", max_len=16)
    assert out.endswith("…")
    assert len(out) <= 16


def _cat(name, amount):
    return {"category_name": name, "amount": Decimal(str(amount))}


def test_build_slices_five_or_fewer_no_other():
    cats = [_cat("A", 50), _cat("B", 30), _cat("C", 20)]
    slices = sc._build_slices(cats, Decimal("100"))
    assert [s.name for s in slices] == ["A", "B", "C"]
    assert all(s.name != sc.OTHER_LABEL for s in slices)


def test_build_slices_groups_remainder_into_other():
    cats = [
        _cat(n, a)
        for n, a in [
            ("A", 60),
            ("B", 50),
            ("C", 40),
            ("D", 30),
            ("E", 20),
            ("F", 7),
            ("G", 3),
        ]
    ]
    total = Decimal("210")
    slices = sc._build_slices(cats, total)
    # top 5 + Прочее
    assert len(slices) == 6
    assert slices[-1].name == sc.OTHER_LABEL
    # Прочее = F + G = 10
    assert slices[-1].amount == Decimal("10")


def test_build_slices_sorted_descending():
    cats = [_cat("small", 10), _cat("big", 90)]
    slices = sc._build_slices(cats, Decimal("100"))
    assert slices[0].name == "big"


def test_build_slices_percent_from_total():
    cats = [_cat("A", 25)]
    slices = sc._build_slices(cats, Decimal("100"))
    assert round(slices[0].percent) == 25


def test_build_slices_empty():
    assert sc._build_slices([], Decimal("0")) == []


from PIL import Image  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _stats(expense_total, income_total, cats):
    et = Decimal(str(expense_total))
    it = Decimal(str(income_total))
    return {
        "expense_total": et,
        "income_total": it,
        "balance": it - et,
        "expense_by_category": [
            {"category_name": n, "amount": Decimal(str(a))} for n, a in cats
        ],
    }


def test_generate_returns_png_of_correct_size():
    stats = _stats(87450, 145000, [("Продукты", 32100), ("Жильё", 25000)])
    buf = sc.generate_summary_card(
        "Семья Терских", "Май 2026", stats, "familyfinancebot"
    )
    data = buf.getvalue()
    assert data[:8] == PNG_SIGNATURE
    buf.seek(0)
    img = Image.open(buf)
    assert img.size == (sc.CARD_WIDTH, sc.CARD_HEIGHT)


def test_generate_handles_many_categories():
    cats = [(f"Кат{i}", 100 - i) for i in range(8)]
    stats = _stats(sum(a for _, a in cats), 0, cats)
    buf = sc.generate_summary_card("Семья", "Май 2026", stats, "familyfinancebot")
    assert Image.open(buf).size == (sc.CARD_WIDTH, sc.CARD_HEIGHT)


def test_generate_handles_zero_and_empty():
    stats = _stats(0, 0, [])
    buf = sc.generate_summary_card(
        "Личные финансы", "Май 2026", stats, "familyfinancebot", is_personal=True
    )
    assert Image.open(buf).size == (sc.CARD_WIDTH, sc.CARD_HEIGHT)


def test_generate_handles_negative_balance():
    stats = _stats(100000, 50000, [("Жильё", 100000)])
    buf = sc.generate_summary_card("Семья", "Май 2026", stats, "familyfinancebot")
    assert Image.open(buf).size == (sc.CARD_WIDTH, sc.CARD_HEIGHT)


def test_generate_without_username_omits_qr():
    # Empty username must not raise (no QR drawn).
    stats = _stats(500, 1000, [("Кофе", 500)])
    buf = sc.generate_summary_card("Семья", "Май 2026", stats, "")
    assert Image.open(buf).size == (sc.CARD_WIDTH, sc.CARD_HEIGHT)
