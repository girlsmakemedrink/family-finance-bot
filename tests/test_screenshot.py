"""Tests for screenshot scanning system — batch mode."""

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
    extract_all_from_text,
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


def test_extract_all_total_keyword():
    """Should extract all amounts including ИТОГО."""
    text = "Молоко 89.00\nХлеб 45.00\nИТОГО 134.00"
    results = extract_all_from_text(text)
    assert len(results) == 3
    amounts = [r.amount for r in results]
    assert Decimal("89.00") in amounts
    assert Decimal("45.00") in amounts
    assert Decimal("134.00") in amounts


def test_extract_all_total_high_confidence():
    """ИТОГО lines should have higher confidence."""
    text = "Молоко 89.00\nИТОГО 134.00"
    results = extract_all_from_text(text)
    total_tx = [r for r in results if r.amount == Decimal("134.00")][0]
    item_tx = [r for r in results if r.amount == Decimal("89.00")][0]
    assert total_tx.confidence == 0.8
    assert item_tx.confidence == 0.5


def test_extract_all_itog():
    """Should extract amount after ИТОГ keyword."""
    text = "ИТОГ: 2500,50"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("2500.50")


def test_extract_all_vsego():
    """Should extract amount after ВСЕГО keyword."""
    text = "Позиция 1 100.00\nВСЕГО = 999.99"
    results = extract_all_from_text(text)
    assert len(results) == 2
    amounts = [r.amount for r in results]
    assert Decimal("999.99") in amounts


def test_extract_all_summa():
    """Should extract amount after СУММА keyword."""
    text = "СУММА: 1 500.00"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("1500.00")


def test_extract_all_k_oplate():
    """Should extract amount after К ОПЛАТЕ keyword."""
    text = "К ОПЛАТЕ 3200.00"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("3200.00")


def test_extract_all_multiple_items():
    """Should extract all individual amounts from receipt."""
    text = "Молоко 150.00\nХлеб 300.50\nСок 75.00"
    results = extract_all_from_text(text)
    assert len(results) == 3
    amounts = sorted([r.amount for r in results])
    assert amounts == [Decimal("75.00"), Decimal("150.00"), Decimal("300.50")]


def test_extract_all_with_descriptions():
    """Should extract descriptions from text before amounts."""
    text = "Молоко 89.00\nХлеб белый 45.00"
    results = extract_all_from_text(text)
    assert len(results) == 2
    milk = [r for r in results if r.amount == Decimal("89.00")][0]
    bread = [r for r in results if r.amount == Decimal("45.00")][0]
    assert milk.description == "Молоко"
    assert bread.description == "Хлеб белый"


def test_extract_all_bank_history_style():
    """Should handle bank history format with descriptions."""
    text = "Пятёрочка 1500.00\nЯндекс Такси 350.00\nАптека 220.50"
    results = extract_all_from_text(text)
    assert len(results) == 3
    assert results[0].description == "Пятёрочка"
    assert results[0].amount == Decimal("1500.00")


def test_extract_all_empty():
    """Empty text should return empty list."""
    assert extract_all_from_text("") == []
    assert extract_all_from_text("   ") == []
    assert extract_all_from_text(None) == []


def test_extract_all_no_numbers():
    """Text without numbers should return empty list."""
    results = extract_all_from_text("просто текст без чисел")
    assert results == []


def test_extract_all_comma_decimal():
    """Should handle comma as decimal separator."""
    text = "ИТОГО 1234,56"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("1234.56")


def test_extract_all_small_amounts_filtered():
    """Amounts less than 1.00 should be filtered out."""
    text = "Скидка 0.50\nМолоко 89.00"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("89.00")


def test_extract_all_fallback_single():
    """When no per-line matches, fallback returns largest amount."""
    text = "some text 42.99 embedded in line with 10.50 too"
    results = extract_all_from_text(text)
    assert len(results) >= 1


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

    member = FamilyMember(
        user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER
    )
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
    assert data.transactions == []
    assert data.current_index == 0
    assert data.saved_count == 0
    assert data.skipped_count == 0
    assert data.category_id is None
