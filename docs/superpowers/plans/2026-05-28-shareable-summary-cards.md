# Shareable Summary Cards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a vertical 1080×1920 PNG "story card" summarizing a family's (or personal) monthly finances, shareable to Telegram/Instagram Stories, with a QR code linking back to the bot.

**Architecture:** One procedural Pillow renderer module (`bot/utils/summary_card.py`) exposing a synchronous `generate_summary_card(...) -> BytesIO`, mirroring the structure of `bot/utils/html_report_export.py`. Two async entry points call it via `asyncio.to_thread`: a new "📤 Поделиться карточкой" button in the `/stats` view, and the existing monthly-summary scheduler. Cyrillic fonts (DejaVuSans) are bundled in `bot/assets/fonts/`.

**Tech Stack:** Python 3, Pillow (PIL), `qrcode` (new), python-telegram-bot 21.x, SQLAlchemy 2.0 async, pytest (`asyncio_mode=auto`).

**Spec:** `docs/superpowers/specs/2026-05-28-shareable-summary-cards-design.md`

---

## File Structure

| File | Responsibility |
|---|---|
| `bot/utils/summary_card.py` (create) | Pure renderer: grouping helpers + `generate_summary_card`. No DB, no `await`. |
| `bot/assets/fonts/DejaVuSans.ttf` (create) | Bundled regular Cyrillic font. |
| `bot/assets/fonts/DejaVuSans-Bold.ttf` (create) | Bundled bold Cyrillic font. |
| `requirements.txt` (modify) | Add `qrcode>=7.4`. |
| `bot/utils/constants.py` (modify) | Russian strings for button / caption / errors. |
| `bot/handlers/statistics.py` (modify) | New callback constant, keyboard button, handler, conversation registration. |
| `bot/scheduler.py` (modify) | Attach a card after each family's monthly HTML report. |
| `tests/test_summary_card.py` (create) | Renderer + grouping unit tests. |
| `tests/test_summary_card_handler.py` (create) | Stats button handler wiring tests. |
| `tests/test_summary_card_scheduler.py` (create) | Scheduler attach/skip/error tests. |

---

## Task 1: Dependencies and bundled fonts

**Files:**
- Modify: `requirements.txt`
- Create: `bot/assets/fonts/DejaVuSans.ttf`, `bot/assets/fonts/DejaVuSans-Bold.ttf`
- Test: `tests/test_summary_card.py`

- [ ] **Step 1: Add the qrcode dependency**

Edit `requirements.txt` — add this line directly after the existing `Pillow>=10.0.0` line:

```
qrcode>=7.4
```

- [ ] **Step 2: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: `qrcode` installs successfully (it pulls no heavy deps; Pillow is already present).

- [ ] **Step 3: Create the fonts directory and obtain the two TTF files**

Run:
```bash
mkdir -p "bot/assets/fonts"
```

Then obtain `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` and place them in `bot/assets/fonts/`. Use whichever source is available on this machine:

- If a system copy exists, copy it (check first):
  ```bash
  for d in /usr/share/fonts/truetype/dejavu /opt/homebrew/share/fonts /usr/local/share/fonts /Library/Fonts; do
    [ -f "$d/DejaVuSans.ttf" ] && cp "$d/DejaVuSans.ttf" "bot/assets/fonts/"
    [ -f "$d/DejaVuSans-Bold.ttf" ] && cp "$d/DejaVuSans-Bold.ttf" "bot/assets/fonts/"
  done
  ```
- Otherwise download the canonical DejaVu 2.37 release and extract just the two files:
  ```bash
  cd "$CLAUDE_JOB_DIR" && \
  curl -L -o dejavu.zip https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip && \
  unzip -o dejavu.zip && \
  cp dejavu-fonts-ttf-2.37/ttf/DejaVuSans.ttf dejavu-fonts-ttf-2.37/ttf/DejaVuSans-Bold.ttf \
     "/Users/kirillterskih/finance calculator/bot/assets/fonts/"
  ```

Verify both files exist:
```bash
ls -la "bot/assets/fonts/DejaVuSans.ttf" "bot/assets/fonts/DejaVuSans-Bold.ttf"
```
Expected: both files listed, non-zero size (DejaVuSans.ttf is ~750 KB).

- [ ] **Step 4: Write the failing test for assets**

Create `tests/test_summary_card.py`:

```python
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
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `pytest tests/test_summary_card.py -v`
Expected: PASS (fonts present and loadable, `qrcode` importable).

- [ ] **Step 6: Commit**

```bash
git add requirements.txt bot/assets/fonts/DejaVuSans.ttf bot/assets/fonts/DejaVuSans-Bold.ttf tests/test_summary_card.py
git commit -m "feat: bundle DejaVu fonts and add qrcode dep for summary cards"
```

---

## Task 2: Renderer module — constants and pure helpers

**Files:**
- Create: `bot/utils/summary_card.py`
- Test: `tests/test_summary_card.py`

- [ ] **Step 1: Write the failing tests for the helpers**

Append to `tests/test_summary_card.py`:

```python
from decimal import Decimal

from bot.utils import summary_card as sc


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
    cats = [_cat(n, a) for n, a in
            [("A", 60), ("B", 50), ("C", 40), ("D", 30), ("E", 20), ("F", 7), ("G", 3)]]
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_summary_card.py -k "hex or truncate or slices" -v`
Expected: FAIL with `ModuleNotFoundError` / `AttributeError` (module/helpers not defined yet).

- [ ] **Step 3: Create the module with constants and helpers**

Create `bot/utils/summary_card.py`:

```python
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
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def _truncate(text: str, max_len: int = MAX_NAME_LENGTH) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _build_slices(expense_by_category: list, expense_total: Decimal) -> List[_Slice]:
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
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_summary_card.py -k "hex or truncate or slices" -v`
Expected: PASS (all helper tests green).

- [ ] **Step 5: Commit**

```bash
git add bot/utils/summary_card.py tests/test_summary_card.py
git commit -m "feat: add summary card module constants and grouping helpers"
```

---

## Task 3: Renderer — `generate_summary_card` (donut + legend + totals + footer/QR)

**Files:**
- Modify: `bot/utils/summary_card.py`
- Test: `tests/test_summary_card.py`

- [ ] **Step 1: Write the failing tests for rendering**

Append to `tests/test_summary_card.py`:

```python
from PIL import Image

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
    buf = sc.generate_summary_card("Семья Терских", "Май 2026", stats, "familyfinancebot")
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
    buf = sc.generate_summary_card("Личные финансы", "Май 2026", stats,
                                   "familyfinancebot", is_personal=True)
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_summary_card.py -k "generate" -v`
Expected: FAIL with `AttributeError: module 'bot.utils.summary_card' has no attribute 'generate_summary_card'`.

- [ ] **Step 3: Implement the rendering functions**

Append to `bot/utils/summary_card.py`:

```python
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
    return qr_img.resize((box_px, box_px), Image.NEAREST)


def _draw_footer(img, draw, bot_username, font_footer, font_small) -> None:
    footer_y = CARD_HEIGHT - MARGIN - 180
    draw.line(
        [(MARGIN, footer_y - 30), (CARD_WIDTH - MARGIN, footer_y - 30)],
        fill=DIVIDER_COLOR, width=2,
    )
    draw.text((MARGIN, footer_y), "Family Finance Bot", font=font_footer, fill=TEXT_COLOR)
    if not bot_username:
        return
    draw.text((MARGIN, footer_y + 56), f"@{bot_username}", font=font_small, fill=MUTED_COLOR)
    qr_px, pad = 180, 16
    plate = qr_px + pad * 2
    plate_x = CARD_WIDTH - MARGIN - plate
    plate_y = footer_y - 10
    draw.rounded_rectangle(
        [plate_x, plate_y, plate_x + plate, plate_y + plate],
        radius=18, fill=(255, 255, 255),
    )
    img.paste(_make_qr_image(f"https://t.me/{bot_username}", qr_px),
              (plate_x + pad, plate_y + pad))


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
    draw.text((MARGIN, MARGIN), f"{period_name} · {title}".upper(),
              font=font_header, fill=MUTED_COLOR)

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
        [cx - hole_d // 2, donut_cy - hole_d // 2,
         cx + hole_d // 2, donut_cy + hole_d // 2],
        fill=BG_COLOR,
    )
    _draw_centered(draw, cx, donut_cy - 30, format_amount(expense_total),
                   font_center_num, TEXT_COLOR)
    _draw_centered(draw, cx, donut_cy + 50, "расходы", font_center_label, MUTED_COLOR)

    # Legend
    legend_y = donut_top + donut_d + 70
    row_h, sq = 64, 34
    for s in slices:
        draw.rounded_rectangle(
            [MARGIN, legend_y + 6, MARGIN + sq, legend_y + 6 + sq],
            radius=8, fill=s.color,
        )
        draw.text((MARGIN + sq + 24, legend_y), _truncate(s.name),
                  font=font_legend, fill=TEXT_COLOR)
        right = f"{format_amount(s.amount)} · {round(s.percent)}%"
        rw = draw.textlength(right, font=font_legend)
        draw.text((CARD_WIDTH - MARGIN - rw, legend_y), right,
                  font=font_legend, fill=MUTED_COLOR)
        legend_y += row_h

    # Totals strip
    totals_y = legend_y + 50
    draw.text((MARGIN, totals_y), f"Доходы {format_amount(income_total)}",
              font=font_totals, fill=INCOME_COLOR)
    bal_color = INCOME_COLOR if balance >= 0 else NEGATIVE_COLOR
    sign = "+" if balance >= 0 else ""
    bal_text = f"Баланс {sign}{format_amount(balance)}"
    bw = draw.textlength(bal_text, font=font_totals)
    draw.text((CARD_WIDTH - MARGIN - bw, totals_y), bal_text,
              font=font_totals, fill=bal_color)

    # Footer + QR
    _draw_footer(img, draw, bot_username, font_footer, font_footer_small)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_summary_card.py -v`
Expected: PASS (all renderer + helper + asset tests green).

- [ ] **Step 5: Sanity-check a sample render visually (optional but recommended)**

Run:
```bash
python -c "from decimal import Decimal as D; from bot.utils import summary_card as sc; \
cats=[('Продукты',D('32100')),('Жильё',D('25000')),('Транспорт',D('12300')),('Развлечения',D('9500')),('Здоровье',D('4200')),('Книги',D('3850'))]; \
stats={'expense_total':D('86950'),'income_total':D('145000'),'balance':D('58050'),'expense_by_category':[{'category_name':n,'amount':a} for n,a in cats]}; \
open('/tmp/card.png','wb').write(sc.generate_summary_card('Семья Терских','Май 2026',stats,'familyfinancebot').getvalue()); print('wrote /tmp/card.png')"
```
Open `/tmp/card.png` and confirm the donut, legend, totals, and QR look right. Tune pixel constants (`donut_d`, `legend_y`, font sizes) if anything overflows or overlaps, then re-run Step 4.

- [ ] **Step 6: Commit**

```bash
git add bot/utils/summary_card.py tests/test_summary_card.py
git commit -m "feat: render shareable summary card PNG (donut, legend, QR)"
```

---

## Task 4: Russian strings in constants

**Files:**
- Modify: `bot/utils/constants.py`
- Test: `tests/test_summary_card_handler.py` (created in Task 5 imports these; verified here by import)

- [ ] **Step 1: Add the strings**

Append to the end of `bot/utils/constants.py`:

```python
# --- Shareable summary cards ---
MSG_SHARE_CARD_BUTTON = "📤 Поделиться карточкой"
MSG_SHARE_CARD_LOADING = "⏳ Готовлю карточку..."
MSG_SHARE_CARD_CAPTION = (
    "📤 <b>Твоя карточка готова!</b>\n\n"
    "Сохрани картинку и поделись ей в историях — "
    "друзья смогут отсканировать QR и тоже начать вести бюджет."
)
MSG_SHARE_CARD_NO_DATA = (
    "❌ Нет данных для карточки за выбранный период.\n\n"
    "Возвращаюсь к статистике..."
)
MSG_SHARE_CARD_ERROR = (
    "❌ <b>Не получилось создать карточку</b>\n\n"
    "Попробуй позже. Возвращаюсь к статистике..."
)
MSG_MONTHLY_CARD_CAPTION = (
    "📤 Карточка месяца — поделись ей в историях!"
)
```

- [ ] **Step 2: Verify the strings import cleanly**

Run:
```bash
python -c "from bot.utils.constants import MSG_SHARE_CARD_BUTTON, MSG_SHARE_CARD_LOADING, MSG_SHARE_CARD_CAPTION, MSG_SHARE_CARD_NO_DATA, MSG_SHARE_CARD_ERROR, MSG_MONTHLY_CARD_CAPTION; print('ok')"
```
Expected: prints `ok`.

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat: add Russian strings for summary card sharing"
```

---

## Task 5: Stats view — share button, handler, and conversation wiring

**Files:**
- Modify: `bot/handlers/statistics.py` (callback constant ~line 74; keyboard ~line 593; new handler near `stats_export_html_handler` ~line 1099; conversation registration ~line 1265)
- Test: `tests/test_summary_card_handler.py`

- [ ] **Step 1: Write the failing handler tests**

Create `tests/test_summary_card_handler.py`:

```python
"""Tests for the /stats 'share card' button handler."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.handlers import statistics
from bot.handlers.statistics import stats_share_card_handler
from bot.utils.constants import MSG_SHARE_CARD_CAPTION


def _context_with_personal_stats():
    user_data = {
        "user_id": 7,
        "stats_type": "personal",
        "stats_year": 2026,
        "stats_month": 5,
        "stats_start_date": None,
        "stats_end_date": None,
    }
    bot = SimpleNamespace(
        send_photo=AsyncMock(),
        get_me=AsyncMock(return_value=SimpleNamespace(username="familyfinancebot")),
    )
    context = SimpleNamespace(user_data=user_data, bot_data={}, bot=bot)
    return context


def _update():
    query = SimpleNamespace(
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=123),
    )
    return SimpleNamespace(callback_query=query), query


def _stats(expense_total, income_total):
    et, it = Decimal(str(expense_total)), Decimal(str(income_total))
    return {
        "expense_total": et,
        "income_total": it,
        "balance": it - et,
        "expense_by_category": [{"category_name": "Кофе", "amount": et}],
    }


def test_share_card_happy_path_sends_photo():
    context = _context_with_personal_stats()
    update, query = _update()

    with patch.object(statistics, "handle_db_operation",
                      AsyncMock(return_value=_stats(500, 1000))), \
         patch.object(statistics, "show_basic_statistics",
                      AsyncMock(return_value=statistics.ConversationState.VIEW_STATS)):
        import asyncio
        asyncio.run(stats_share_card_handler(update, context))

    assert context.bot.send_photo.await_count == 1
    kwargs = context.bot.send_photo.await_args.kwargs
    assert kwargs["caption"] == MSG_SHARE_CARD_CAPTION
    # photo must be a file-like (BytesIO)
    assert hasattr(kwargs["photo"], "read")


def test_share_card_no_data_does_not_send_photo():
    context = _context_with_personal_stats()
    update, query = _update()

    with patch.object(statistics, "handle_db_operation",
                      AsyncMock(return_value=_stats(0, 0))), \
         patch.object(statistics, "show_basic_statistics",
                      AsyncMock(return_value=statistics.ConversationState.VIEW_STATS)):
        import asyncio
        asyncio.run(stats_share_card_handler(update, context))

    assert context.bot.send_photo.await_count == 0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_summary_card_handler.py -v`
Expected: FAIL with `ImportError: cannot import name 'stats_share_card_handler'`.

- [ ] **Step 3: Add the callback constant**

In `bot/handlers/statistics.py`, in class `CallbackPattern` (after line 74 `STATS_EXPORT_HTML = "stats_export_html"`), add:

```python
    STATS_SHARE_CARD = "stats_share_card"
```

- [ ] **Step 4: Add the button to the stats view keyboard**

In `build_stats_view_keyboard` (~line 593), replace the keyboard list so the share button sits on its own row above the existing row:

```python
        keyboard = [
            [
                InlineKeyboardButton(
                    MSG_SHARE_CARD_BUTTON,
                    callback_data=CallbackPattern.STATS_SHARE_CARD,
                ),
            ],
            [
                InlineKeyboardButton(
                    f"{Emoji.EXPORT} HTML отчет",
                    callback_data=CallbackPattern.STATS_EXPORT_HTML,
                ),
                InlineKeyboardButton(
                    f"{Emoji.DOCUMENT} Детализация",
                    callback_data=CallbackPattern.STATS_DETAILED_REPORT,
                ),
            ],
        ]
```

Add the import: in the `from bot.utils.constants import (...)` block (lines 19-26), add `MSG_SHARE_CARD_BUTTON,` and the other new constants:

```python
from bot.utils.constants import (
    ERROR_USER_NOT_REGISTERED,
    HTML_PARSE_MODE,
    MSG_PREMIUM_UPGRADE,
    MSG_SHARE_CARD_BUTTON,
    MSG_SHARE_CARD_CAPTION,
    MSG_SHARE_CARD_ERROR,
    MSG_SHARE_CARD_LOADING,
    MSG_SHARE_CARD_NO_DATA,
    MSG_STATS_PREMIUM_ONLY,
    PREMIUM_STARS_PRICE,
    TELEGRAM_MAX_MESSAGE_LENGTH,
)
```

- [ ] **Step 5: Add the handler function**

In `bot/handlers/statistics.py`, immediately after `stats_export_html_handler` (after line 1188, before `stats_cancel`), add:

```python
async def stats_share_card_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Render the current period as a shareable image and send it as a photo."""
    import asyncio

    from bot.utils.summary_card import generate_summary_card

    query = update.callback_query
    await query.answer()
    await query.edit_message_text(MSG_SHARE_CARD_LOADING)

    stats_data = StatsData.from_context(context)
    user_id = context.user_data.get("user_id")
    if not user_id:
        await query.edit_message_text(ErrorMessage.STATS_ERROR)
        return ConversationState.VIEW_STATS

    is_family = stats_data.stats_type == StatsType.FAMILY
    entity_id = stats_data.family_id if is_family else user_id

    async def get_statistics(session):
        return await crud.get_period_financial_statistics(
            session,
            entity_id,
            stats_data.start_date,
            stats_data.end_date,
            is_family=is_family,
        )

    stats = await handle_db_operation(
        get_statistics, "Error getting statistics for share card"
    )

    income_total = stats.get("income_total", 0) if stats else 0
    expense_total = stats.get("expense_total", 0) if stats else 0
    if not stats or (income_total == 0 and expense_total == 0):
        await query.edit_message_text(MSG_SHARE_CARD_NO_DATA)
        return await show_basic_statistics(query, context)

    period_name = format_period_name(stats_data.year, stats_data.month)
    title = stats_data.family_name if is_family else "Личные финансы"

    bot_username = context.bot_data.get("bot_username")
    if not bot_username:
        bot_username = (await context.bot.get_me()).username
        context.bot_data["bot_username"] = bot_username

    try:
        card = await asyncio.to_thread(
            generate_summary_card,
            title,
            period_name,
            stats,
            bot_username,
            is_personal=not is_family,
        )
        await context.bot.send_photo(
            chat_id=query.message.chat_id,
            photo=card,
            caption=MSG_SHARE_CARD_CAPTION,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=get_back_button("stats_start"),
        )
        return await show_basic_statistics(query, context)

    except Exception as e:
        logger.error(f"Error creating summary card: {e}", exc_info=True)
        await query.edit_message_text(MSG_SHARE_CARD_ERROR)
        return await show_basic_statistics(query, context)
```

> Note: `ErrorMessage.STATS_ERROR` is defined in `bot/handlers/statistics.py` (~line 135). The existing `stats_export_html_handler` uses `ErrorMessage.MISSING_DATA` on this branch, but that attribute is never defined (a latent bug that only survives because `user_id` is always set in `VIEW_STATS`) — do **not** copy it; use `STATS_ERROR`.

- [ ] **Step 6: Register the handler in the VIEW_STATS state**

In the `stats_handler` ConversationHandler, inside `ConversationState.VIEW_STATS` (the list starting ~line 1265), add as the first entry:

```python
            CallbackQueryHandler(
                stats_share_card_handler,
                pattern=f"^{CallbackPattern.STATS_SHARE_CARD}$",
            ),
```

- [ ] **Step 7: Run the handler tests to verify they pass**

Run: `pytest tests/test_summary_card_handler.py -v`
Expected: PASS (both tests green).

- [ ] **Step 8: Run the full statistics test module to check for regressions**

Run: `pytest tests/ -k "stats or statistic" -v`
Expected: PASS (no regressions in existing statistics tests).

- [ ] **Step 9: Commit**

```bash
git add bot/handlers/statistics.py tests/test_summary_card_handler.py
git commit -m "feat: add share-card button and handler to /stats view"
```

---

## Task 6: Scheduler — attach card to monthly summary

**Files:**
- Modify: `bot/scheduler.py` (`send_monthly_summary` ~lines 56-138; the caller ~line 232)
- Test: `tests/test_summary_card_scheduler.py`

- [ ] **Step 1: Write the failing scheduler tests**

Create `tests/test_summary_card_scheduler.py`:

```python
"""Tests for attaching a summary card to the monthly summary."""

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import scheduler


def _user():
    return SimpleNamespace(id=1, telegram_id=555)


def _stats(expense_total, income_total):
    et, it = Decimal(str(expense_total)), Decimal(str(income_total))
    return {
        "expense_total": et,
        "income_total": it,
        "balance": it - et,
        "expense_by_category": [{"category_name": "Кофе", "amount": et}],
    }


def _bot():
    return SimpleNamespace(
        send_document=AsyncMock(),
        send_message=AsyncMock(),
        send_photo=AsyncMock(),
    )


def test_monthly_summary_attaches_card_when_expenses_exist():
    bot = _bot()
    with patch("bot.utils.html_report_export.export_monthly_report",
               AsyncMock(return_value=b"<html/>")), \
         patch("bot.utils.html_report_export.generate_report_filename",
               return_value="r.html"):
        asyncio.run(scheduler.send_monthly_summary(
            bot, _user(), _stats(500, 1000), "Май 2026",
            family_name="Семья", bot_username="familyfinancebot"))
    assert bot.send_photo.await_count == 1


def test_monthly_summary_skips_card_when_no_expenses():
    bot = _bot()
    asyncio.run(scheduler.send_monthly_summary(
        bot, _user(), _stats(0, 0), "Май 2026",
        family_name="Семья", bot_username="familyfinancebot"))
    # no operations -> plain text only, no photo
    assert bot.send_photo.await_count == 0


def test_monthly_summary_survives_card_error():
    bot = _bot()
    with patch("bot.utils.html_report_export.export_monthly_report",
               AsyncMock(return_value=b"<html/>")), \
         patch("bot.utils.html_report_export.generate_report_filename",
               return_value="r.html"), \
         patch("bot.utils.summary_card.generate_summary_card",
               side_effect=RuntimeError("boom")):
        asyncio.run(scheduler.send_monthly_summary(
            bot, _user(), _stats(500, 1000), "Май 2026",
            family_name="Семья", bot_username="familyfinancebot"))
    # report still delivered despite card failure
    assert bot.send_document.await_count == 1
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_summary_card_scheduler.py -v`
Expected: FAIL — `send_monthly_summary` does not accept `bot_username` yet (TypeError), and never calls `send_photo`.

- [ ] **Step 3: Extend `send_monthly_summary` to attach a card**

In `bot/scheduler.py`, change the signature (line 56-58) to add `bot_username`:

```python
async def send_monthly_summary(
    bot: Bot, user, summary_data: dict, month_name: str,
    family_name: str = None, bot_username: str = None,
) -> None:
```

Then, immediately after the existing `send_document(...)` call block (after line 127, before the `logger.info(... HTML report ...)` line), insert the card-send block:

```python
        # Attach a shareable image card (best-effort; never block the report).
        try:
            import asyncio as _asyncio

            from bot.utils.constants import MSG_MONTHLY_CARD_CAPTION
            from bot.utils.summary_card import generate_summary_card

            card = await _asyncio.to_thread(
                generate_summary_card,
                family_name or "Семья",
                month_name,
                summary_data,
                bot_username or "",
            )
            await bot.send_photo(
                chat_id=user.telegram_id,
                photo=card,
                caption=MSG_MONTHLY_CARD_CAPTION,
                parse_mode=HTML_PARSE_MODE,
            )
        except Exception as card_err:
            logger.error(
                f"Failed to attach summary card for user {user.id}: {card_err}"
            )
```

(The early `return` on the no-operations branch at line 87 already prevents a card when there are zero expenses and zero income — that path is unchanged.)

- [ ] **Step 4: Pass the bot username from the caller**

In `check_and_send_monthly_summaries`, fetch the username once before the user loop, then pass it down.

After line 152 (`logger.info("Today is 1st day of month, ...")`), add:

```python
    try:
        bot_username = (await bot.get_me()).username
    except Exception:
        bot_username = None
```

Then update the `send_monthly_summary` call (~line 232) to pass it:

```python
                        await send_monthly_summary(
                            bot, user, summary, month_name, family.name,
                            bot_username=bot_username,
                        )
```

- [ ] **Step 5: Run the scheduler tests to verify they pass**

Run: `pytest tests/test_summary_card_scheduler.py -v`
Expected: PASS (attach / skip / survive-error all green).

- [ ] **Step 6: Commit**

```bash
git add bot/scheduler.py tests/test_summary_card_scheduler.py
git commit -m "feat: attach shareable card to monthly summary in scheduler"
```

---

## Task 7: Full suite + lint, final verification

**Files:** none (verification only)

- [ ] **Step 1: Run the full test suite**

Run: `make test`
Expected: all tests pass (the prior 335 plus the new summary-card tests).

- [ ] **Step 2: Lint and format**

Run: `make format && make lint`
Expected: black reformats nothing material; flake8 (line=100) and mypy report no new errors in the changed files. Fix any line-length or unused-import issues introduced.

- [ ] **Step 3: Final commit if formatting changed anything**

```bash
git add -A
git commit -m "chore: format and lint summary card feature"
```

(Skip this commit if `git status` is clean after Step 2.)

---

## Notes for the implementer

- **Money is `Decimal`** end-to-end. `format_amount` accepts `Decimal | float` and returns e.g. `"87 450 ₽"`.
- **HTML parse mode** for all captions (`HTML_PARSE_MODE`); the captions here contain no user-supplied strings, so no escaping is needed. If you later interpolate a family name into a caption, wrap it with `html.escape`.
- **No `@pytest.mark.asyncio`** — pytest runs in auto mode. The handler/scheduler tests above call the coroutines via `asyncio.run(...)` inside sync test functions on purpose (they mock the DB layer, so no event-loop fixture is needed).
- **Pillow draw is blocking** — both entry points wrap `generate_summary_card` in `asyncio.to_thread`.
- **Deployment** (only after merge + user authorization): per `CLAUDE.md` — ssh to prod, `git pull`, `pip install -r requirements.txt` (picks up `qrcode`; the bundled fonts arrive via git), `alembic upgrade head` (no-op, no schema change), `systemctl restart family-finance-bot`.
