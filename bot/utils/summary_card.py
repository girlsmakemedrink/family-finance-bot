"""Shareable monthly summary card (story-format PNG) rendered with Pillow.

Mirrors the structure of html_report_export.py but produces a 1080x1920 PNG
suitable for Telegram / Instagram Stories. Pure and synchronous: callers in
async code must invoke generate_summary_card via asyncio.to_thread.
"""

import io
import logging
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import List, Tuple

logger = logging.getLogger(__name__)

# --- Canvas ---
CARD_WIDTH = 1080
CARD_HEIGHT = 1920
MARGIN = 80

# --- Dark theme (matches html_report_export) ---
BG_COLOR = (22, 24, 29)  # #16181d
TEXT_COLOR = (232, 232, 232)  # #e8e8e8
MUTED_COLOR = (158, 158, 158)  # #9e9e9e
DIVIDER_COLOR = (60, 60, 64)
EMPTY_DONUT_COLOR = (46, 46, 48)
INCOME_COLOR = (129, 199, 132)  # #81C784
NEGATIVE_COLOR = (229, 115, 115)  # #E57373

# Same 10 colors as html_report_export._get_pie_palette("expense", n).
EXPENSE_PALETTE_HEX = [
    "#E57373",
    "#FFB74D",
    "#9575CD",
    "#4FC3F7",
    "#81C784",
    "#F06292",
    "#FFD54F",
    "#64B5F6",
    "#AED581",
    "#FF8A65",
]

MAX_LEGEND_CATEGORIES = 5
OTHER_LABEL = "Прочее"
MAX_NAME_LENGTH = 16

_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_REGULAR_PATH = _FONTS_DIR / "DejaVuSans.ttf"
_BOLD_PATH = _FONTS_DIR / "DejaVuSans-Bold.ttf"


@dataclass
class _Slice:
    name: str
    amount: Decimal
    color: Tuple[int, int, int]
    percent: float


def _hex_to_rgb(value: str) -> Tuple[int, int, int]:
    value = value.lstrip("#")
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))  # noqa: E203
    return r, g, b


def _truncate(text: str, max_len: int = MAX_NAME_LENGTH) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _build_slices(
    expense_by_category: List[dict], expense_total: Decimal
) -> List[_Slice]:
    """Sort categories desc, keep top 5, fold the rest into 'Прочее'.

    Percentages are recomputed from amount/total so they stay consistent
    after grouping (a pre-rounded 'percentage' field may not sum to 100).
    """
    cats = sorted(expense_by_category, key=lambda c: c["amount"], reverse=True)
    if not cats:
        return []

    top = cats[:MAX_LEGEND_CATEGORIES]
    rest = cats[MAX_LEGEND_CATEGORIES:]

    palette = [_hex_to_rgb(h) for h in EXPENSE_PALETTE_HEX]
    total = expense_total if expense_total and expense_total > 0 else Decimal("1")
    slices: List[_Slice] = []

    for i, cat in enumerate(top):
        amount = cat["amount"]
        slices.append(
            _Slice(
                name=cat["category_name"],
                amount=amount,
                color=palette[i % len(palette)],
                percent=float(amount) / float(total) * 100,
            )
        )

    if rest:
        rest_amount = sum((c["amount"] for c in rest), Decimal("0"))
        slices.append(
            _Slice(
                name=OTHER_LABEL,
                amount=rest_amount,
                color=palette[MAX_LEGEND_CATEGORIES % len(palette)],
                percent=float(rest_amount) / float(total) * 100,
            )
        )

    return slices


def _draw_centered(draw, cx, cy, text, font, fill) -> None:
    w = draw.textlength(text, font=font)
    ascent, descent = font.getmetrics()
    draw.text((cx - w / 2, cy - (ascent + descent) / 2), text, font=font, fill=fill)


def _make_qr_image(data: str, box_px: int):
    import qrcode
    from PIL import Image

    qr = qrcode.QRCode(border=2, box_size=10)
    qr.add_data(data)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return qr_img.resize((box_px, box_px), Image.Resampling.NEAREST)


def _draw_footer(img, draw, bot_username, font_footer, font_small) -> None:
    footer_y = CARD_HEIGHT - MARGIN - 180
    draw.line(
        [(MARGIN, footer_y - 30), (CARD_WIDTH - MARGIN, footer_y - 30)],
        fill=DIVIDER_COLOR,
        width=2,
    )
    draw.text(
        (MARGIN, footer_y), "Family Finance Bot", font=font_footer, fill=TEXT_COLOR
    )
    if not bot_username:
        return
    draw.text(
        (MARGIN, footer_y + 56), f"@{bot_username}", font=font_small, fill=MUTED_COLOR
    )
    qr_px, pad = 180, 16
    plate = qr_px + pad * 2
    plate_x = CARD_WIDTH - MARGIN - plate
    plate_y = footer_y - 10
    draw.rounded_rectangle(
        [plate_x, plate_y, plate_x + plate, plate_y + plate],
        radius=18,
        fill=(255, 255, 255),
    )
    img.paste(
        _make_qr_image(f"https://t.me/{bot_username}", qr_px),
        (plate_x + pad, plate_y + pad),
    )


def generate_summary_card(
    title: str,
    period_name: str,
    stats: dict,
    bot_username: str,
    *,
    is_personal: bool = False,
) -> io.BytesIO:
    """Render a 1080x1920 PNG story card. Returns a BytesIO positioned at 0.

    Synchronous / CPU-bound — async callers must wrap in asyncio.to_thread.
    """
    from PIL import Image, ImageDraw, ImageFont

    from bot.utils.formatters import format_amount

    expense_total = stats.get("expense_total") or Decimal("0")
    income_total = stats.get("income_total") or Decimal("0")
    balance = stats.get("balance")
    if balance is None:
        balance = income_total - expense_total
    expense_by_category = stats.get("expense_by_category") or []

    slices = _build_slices(expense_by_category, expense_total)

    img = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(img)

    font_header = ImageFont.truetype(str(_BOLD_PATH), 34)
    font_center_num = ImageFont.truetype(str(_BOLD_PATH), 84)
    font_center_label = ImageFont.truetype(str(_REGULAR_PATH), 34)
    font_legend = ImageFont.truetype(str(_REGULAR_PATH), 40)
    font_totals = ImageFont.truetype(str(_BOLD_PATH), 44)
    font_footer = ImageFont.truetype(str(_BOLD_PATH), 40)
    font_footer_small = ImageFont.truetype(str(_REGULAR_PATH), 32)

    # Header
    draw.text(
        (MARGIN, MARGIN),
        f"{period_name} · {title}".upper(),
        font=font_header,
        fill=MUTED_COLOR,
    )

    # Donut
    donut_d = 620
    cx = CARD_WIDTH // 2
    donut_top = MARGIN + 120
    box = [cx - donut_d // 2, donut_top, cx + donut_d // 2, donut_top + donut_d]
    donut_cy = donut_top + donut_d // 2
    slice_total = float(sum((s.amount for s in slices), Decimal("0")))
    if slices and slice_total > 0:
        start = -90.0
        for s in slices:
            sweep = float(s.amount) / slice_total * 360
            draw.pieslice(box, start, start + sweep, fill=s.color)
            start += sweep
    else:
        draw.ellipse(box, fill=EMPTY_DONUT_COLOR)

    # Center hole + total
    hole_d = 400
    draw.ellipse(
        [
            cx - hole_d // 2,
            donut_cy - hole_d // 2,
            cx + hole_d // 2,
            donut_cy + hole_d // 2,
        ],
        fill=BG_COLOR,
    )
    _draw_centered(
        draw,
        cx,
        donut_cy - 30,
        format_amount(expense_total),
        font_center_num,
        TEXT_COLOR,
    )
    _draw_centered(draw, cx, donut_cy + 50, "расходы", font_center_label, MUTED_COLOR)

    # Legend
    legend_y = donut_top + donut_d + 70
    row_h, sq = 64, 34
    for s in slices:
        draw.rounded_rectangle(
            [MARGIN, legend_y + 6, MARGIN + sq, legend_y + 6 + sq],
            radius=8,
            fill=s.color,
        )
        draw.text(
            (MARGIN + sq + 24, legend_y),
            _truncate(s.name),
            font=font_legend,
            fill=TEXT_COLOR,
        )
        right = f"{format_amount(s.amount)} · {round(s.percent)}%"
        rw = draw.textlength(right, font=font_legend)
        draw.text(
            (CARD_WIDTH - MARGIN - rw, legend_y),
            right,
            font=font_legend,
            fill=MUTED_COLOR,
        )
        legend_y += row_h

    # Totals strip
    totals_y = legend_y + 50
    draw.text(
        (MARGIN, totals_y),
        f"Доходы {format_amount(income_total)}",
        font=font_totals,
        fill=INCOME_COLOR,
    )
    bal_color = INCOME_COLOR if balance >= 0 else NEGATIVE_COLOR
    sign = "+" if balance > 0 else ""
    bal_text = f"Баланс {sign}{format_amount(balance)}"
    bw = draw.textlength(bal_text, font=font_totals)
    draw.text(
        (CARD_WIDTH - MARGIN - bw, totals_y), bal_text, font=font_totals, fill=bal_color
    )

    # Footer + QR
    _draw_footer(img, draw, bot_username, font_footer, font_footer_small)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
