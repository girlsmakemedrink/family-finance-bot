"""Recent operations handler (last 10 expenses + incomes)."""

import html
import logging
from typing import Any, Optional

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot.database import crud, get_db
from bot.utils.constants import ERROR_USER_NOT_REGISTERED, HTML_PARSE_MODE
from bot.utils.formatters import format_amount, format_datetime, truncate_text
from bot.utils.helpers import get_user_id
from bot.utils.keyboards import get_home_button

logger = logging.getLogger(__name__)


CALLBACK_RECENT_OPS = "recent_ops"
RECENT_OPERATIONS_LIMIT = 10
TRUNCATED_DESCRIPTION_LENGTH = 80
RECENT_OPERATIONS_TITLE = "🕘 <b>Мои последние операции</b>"
INCOME_OPERATION_TYPE = "income"
INCOME_EMOJI = "💹"
EXPENSE_EMOJI = "💸"
INCOME_LABEL = "Доход"
EXPENSE_LABEL = "Расход"


async def _reply_or_edit(
    update: Update,
    query,
    text: str,
    reply_markup: InlineKeyboardMarkup,
    parse_mode: Optional[str] = None,
) -> None:
    """Reply to message or edit callback message with preserved branch order."""
    message_kwargs: dict[str, Any] = {"reply_markup": reply_markup}
    if parse_mode is not None:
        message_kwargs["parse_mode"] = parse_mode

    if query:
        await query.edit_message_text(text, **message_kwargs)
        return

    if update.message:
        await update.message.reply_text(text, **message_kwargs)


def _pick_family_scope(
    context: ContextTypes.DEFAULT_TYPE,
    families: list,
) -> tuple[list[int], str, Optional[int]]:
    """Pick family scope for recent operations.

    Returns:
        (family_ids, label, single_family_id)
    """
    family_ids = [f.id for f in families] if families else []
    selected_id = (context.user_data or {}).get("selected_family_id")

    if selected_id is not None and selected_id in family_ids:
        selected_family = next((f for f in families if f.id == selected_id), None)
        label = selected_family.name if selected_family else "Семья"
        return ([int(selected_id)], label, int(selected_id))

    if len(family_ids) == 1:
        return ([int(family_ids[0])], families[0].name, int(family_ids[0]))

    return (family_ids, "Все семьи", None)


def _get_operation_presentation(op_type: str) -> tuple[str, str]:
    """Map operation type to visual representation."""
    if op_type == INCOME_OPERATION_TYPE:
        return INCOME_EMOJI, INCOME_LABEL
    return EXPENSE_EMOJI, EXPENSE_LABEL


async def recent_operations_show(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show last recent operations for current user."""
    query = update.callback_query
    if query:
        await query.answer()

    user_id = await get_user_id(update, context)
    if not user_id:
        await _reply_or_edit(
            update,
            query,
            ERROR_USER_NOT_REGISTERED,
            reply_markup=get_home_button(),
        )
        return

    async for session in get_db():
        try:
            families = await crud.get_user_families(session, user_id)
            if not families:
                text = (
                    f"{RECENT_OPERATIONS_TITLE}\n"
                    f"<i>(показываю последние {RECENT_OPERATIONS_LIMIT})</i>\n\n"
                    "❌ Ты не состоишь ни в одной семье.\n"
                    "Сначала создайте семью или присоединитесь к существующей."
                )
                await _reply_or_edit(
                    update,
                    query,
                    text,
                    reply_markup=get_home_button(),
                    parse_mode=HTML_PARSE_MODE,
                )
                return

            family_ids, label, single_family_id = _pick_family_scope(context, families)

            operations = await crud.get_recent_user_operations(
                session,
                user_id=user_id,
                family_ids=family_ids,
                limit=RECENT_OPERATIONS_LIMIT,
            )

            lines: list[str] = [
                RECENT_OPERATIONS_TITLE,
                f"<i>(показываю последние {RECENT_OPERATIONS_LIMIT})</i>",
                f"📌 Область: <b>{html.escape(label)}</b>",
                "",
            ]

            if not operations:
                lines.append("✨ Операций пока нет.")
                text = "\n".join(lines).strip()
                reply_markup = get_home_button()
            else:
                show_family_name = single_family_id is None and len(family_ids) > 1
                for i, op in enumerate(operations, start=1):
                    kind_emoji, kind_text = _get_operation_presentation(
                        str(op.get("op_type", ""))
                    )

                    amount_str = format_amount(op["amount"])
                    dt_str = format_datetime(op["date"])
                    category = f"{op['category_icon']} {op['category_name']}"

                    lines.append(
                        f"{i}. {kind_emoji} <b>{kind_text}</b> — <b>{amount_str}</b>"
                    )
                    lines.append(f"   {html.escape(category)} • {html.escape(dt_str)}")

                    if show_family_name:
                        lines.append(f"   👨‍👩‍👧‍👦 {html.escape(op['family_name'])}")

                    desc = op.get("description")
                    if desc:
                        safe_desc = html.escape(
                            truncate_text(
                                str(desc), max_length=TRUNCATED_DESCRIPTION_LENGTH
                            )
                        )
                        lines.append(f"   📝 {safe_desc}")

                    lines.append("")

                text = "\n".join(lines).strip()

                from bot.utils.keyboards import build_inline_keyboard

                op_buttons: list[list[tuple[str, str]]] = []
                row: list[tuple[str, str]] = []
                for i, op in enumerate(operations, start=1):
                    prefix = "e" if op["op_type"] == "expense" else "i"
                    row.append((str(i), f"op_{prefix}_{op['id']}"))
                    if len(row) == 5:
                        op_buttons.append(row)
                        row = []
                if row:
                    op_buttons.append(row)

                op_buttons.append([("🏠 Главное меню", "start")])
                reply_markup = build_inline_keyboard(op_buttons)

            await _reply_or_edit(
                update,
                query,
                text,
                reply_markup=reply_markup,
                parse_mode=HTML_PARSE_MODE,
            )

            logger.info(
                "Shown recent operations to user_id=%s (ops=%s)",
                user_id,
                len(operations),
            )
            return
        except Exception as e:
            logger.error("Error showing recent operations: %s", e, exc_info=True)
            text = "❌ Произошла ошибка при загрузке операций. Попробуй позже."
            await _reply_or_edit(
                update,
                query,
                text,
                reply_markup=get_home_button(),
            )
            return


recent_operations_callback_handler = CallbackQueryHandler(
    recent_operations_show,
    pattern=f"^{CALLBACK_RECENT_OPS}$",
)

recent_operations_command_handler = CommandHandler(
    "recent",
    recent_operations_show,
)
