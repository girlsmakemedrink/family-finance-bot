"""Tests for screenshot scanning system."""

from decimal import Decimal

from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Family,
    FamilyMember,
    RoleEnum,
    User,
)
from bot.handlers.screenshot import ScanData
from bot.utils.ai_extractor import (
    ExtractedTransaction,
    extract_from_text,
    match_category,
)


def test_extracted_transaction_defaults():
    tx = ExtractedTransaction()
    assert tx.amount is None
    assert tx.currency is None
    assert tx.description is None
    assert tx.category_suggestion is None
    assert tx.transaction_type == "expense"
    assert tx.confidence == 0.0


def test_extract_from_text_total_keyword():
    """Should extract amount after ИТОГО keyword."""
    text = "Молоко 89.00\nХлеб 45.00\nИТОГО 134.00"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("134.00")
    assert result.confidence == 0.8


def test_extract_from_text_itog():
    """Should extract amount after ИТОГ keyword."""
    text = "ИТОГ: 2500,50"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("2500.50")


def test_extract_from_text_vsego():
    """Should extract amount after ВСЕГО keyword."""
    text = "Позиция 1\nВСЕГО = 999.99"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("999.99")


def test_extract_from_text_summa():
    """Should extract amount after СУММА keyword."""
    text = "СУММА: 1 500.00"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("1500.00")


def test_extract_from_text_k_oplate():
    """Should extract amount after К ОПЛАТЕ keyword."""
    text = "К ОПЛАТЕ 3200.00"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("3200.00")


def test_extract_from_text_fallback_largest():
    """Without total keyword, should pick the largest price."""
    text = "Молоко 150.00\nХлеб 300.50\nСок 75.00"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("300.50")
    assert result.confidence == 0.4


def test_extract_from_text_merchant_ooo():
    """Should extract merchant name from ООО pattern."""
    text = 'ООО "Пятёрочка"\nИТОГО 500.00'
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("500.00")
    assert result.description == "Пятёрочка"


def test_extract_from_text_empty():
    """Empty text should return None."""
    assert extract_from_text("") is None
    assert extract_from_text("   ") is None
    assert extract_from_text(None) is None


def test_extract_from_text_no_numbers():
    """Text without numbers should return None."""
    result = extract_from_text("просто текст без чисел")
    assert result is None


def test_extract_from_text_comma_decimal():
    """Should handle comma as decimal separator."""
    text = "ИТОГО 1234,56"
    result = extract_from_text(text)
    assert result is not None
    assert result.amount == Decimal("1234.56")


async def test_create_expense_with_receipt_photo_id(test_session):
    """create_expense should accept and store receipt_photo_id."""
    user = User(telegram_id=888000101, name="Receipt Test")
    family = Family(name="Receipt Fam", invite_code="RCPTST01")
    category = Category(name="Receipt Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)
    await test_session.commit()

    expense = await crud.create_expense(
        test_session,
        user_id=user.id,
        family_id=family.id,
        category_id=category.id,
        amount=Decimal("1500.00"),
        description="Пятёрочка",
        receipt_photo_id="AgACAgIAAxkBAAI_test_photo_id",
    )
    await test_session.refresh(expense)

    assert expense.receipt_photo_id == "AgACAgIAAxkBAAI_test_photo_id"
    assert expense.amount == Decimal("1500.00")
    assert expense.description == "Пятёрочка"


async def test_match_category_exact(test_session):
    family = Family(name="Match Fam", invite_code="MATCH001")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    cat = Category(
        name="Продукты",
        icon="🛒",
        is_default=True,
        category_type=CategoryTypeEnum.EXPENSE,
    )
    test_session.add(cat)
    await test_session.commit()
    await test_session.refresh(cat)

    result = await match_category(test_session, family.id, "Продукты")
    assert result is not None
    assert result.name == "Продукты"


async def test_match_category_case_insensitive(test_session):
    family = Family(name="Match Fam 2", invite_code="MATCH002")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    cat = Category(
        name="Транспорт",
        icon="🚗",
        is_default=True,
        category_type=CategoryTypeEnum.EXPENSE,
    )
    test_session.add(cat)
    await test_session.commit()
    await test_session.refresh(cat)

    result = await match_category(test_session, family.id, "транспорт")
    assert result is not None
    assert result.name == "Транспорт"


async def test_match_category_no_match(test_session):
    family = Family(name="Match Fam 3", invite_code="MATCH003")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    result = await match_category(test_session, family.id, "Несуществующая")
    assert result is None


async def test_match_category_none_suggestion(test_session):
    family = Family(name="Match Fam 4", invite_code="MATCH004")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    result = await match_category(test_session, family.id, None)
    assert result is None


def test_scan_data_defaults():
    data = ScanData()
    assert data.family_id is None
    assert data.photo_file_id is None
    assert data.amount is None
    assert data.category_id is None
    assert data.description is None
