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
BG_COLOR = (22, 24, 29)          # #16181d
TEXT_COLOR = (232, 232, 232)     # #e8e8e8
MUTED_COLOR = (158, 158, 158)    # #9e9e9e
DIVIDER_COLOR = (60, 60, 64)
EMPTY_DONUT_COLOR = (46, 46, 48)
INCOME_COLOR = (129, 199, 132)   # #81C784
NEGATIVE_COLOR = (229, 115, 115) # #E57373

# Same 10 colors as html_report_export._get_pie_palette("expense", n).
EXPENSE_PALETTE_HEX = [
    "#E57373", "#FFB74D", "#9575CD", "#4FC3F7", "#81C784",
    "#F06292", "#FFD54F", "#64B5F6", "#AED581", "#FF8A65",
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
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return r, g, b


def _truncate(text: str, max_len: int = MAX_NAME_LENGTH) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _build_slices(expense_by_category: List[dict], expense_total: Decimal) -> List[_Slice]:
    """Sort categories desc, keep top 5, fold the rest into 'Прочее'.

    Percentages are recomputed from amount/total so they stay consistent
    after grouping (a pre-rounded 'percentage' field may not sum to 100).
    """
    cats = sorted(
        expense_by_category, key=lambda c: c["amount"], reverse=True
    )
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
