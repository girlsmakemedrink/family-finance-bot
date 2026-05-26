"""Tests for screenshot scanning system."""

import json
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from bot.utils.ai_extractor import ExtractedTransaction, parse_extraction_response


def test_extracted_transaction_defaults():
    tx = ExtractedTransaction()
    assert tx.amount is None
    assert tx.currency is None
    assert tx.description is None
    assert tx.category_suggestion is None
    assert tx.transaction_type == "expense"
    assert tx.confidence == 0.0


def test_parse_extraction_response_valid():
    raw = json.dumps({
        "amount": "1500.00",
        "currency": "RUB",
        "description": "Пятёрочка",
        "category_suggestion": "Продукты",
        "transaction_type": "expense",
        "confidence": 0.95,
    })
    result = parse_extraction_response(raw)
    assert result.amount == Decimal("1500.00")
    assert result.description == "Пятёрочка"
    assert result.category_suggestion == "Продукты"
    assert result.confidence == 0.95


def test_parse_extraction_response_partial():
    raw = json.dumps({"amount": "250", "confidence": 0.6})
    result = parse_extraction_response(raw)
    assert result.amount == Decimal("250")
    assert result.description is None
    assert result.category_suggestion is None


def test_parse_extraction_response_invalid_json():
    result = parse_extraction_response("not json at all")
    assert result is None


def test_parse_extraction_response_no_amount():
    raw = json.dumps({"description": "Something", "confidence": 0.5})
    result = parse_extraction_response(raw)
    assert result is None


def test_parse_extraction_response_invalid_amount():
    raw = json.dumps({"amount": "abc", "confidence": 0.5})
    result = parse_extraction_response(raw)
    assert result is None


from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Expense,
    Family,
    FamilyMember,
    RoleEnum,
    User,
)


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


from bot.utils.ai_extractor import match_category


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


from bot.handlers.screenshot import ScanData


def test_scan_data_defaults():
    data = ScanData()
    assert data.family_id is None
    assert data.photo_file_id is None
    assert data.amount is None
    assert data.category_id is None
    assert data.description is None
