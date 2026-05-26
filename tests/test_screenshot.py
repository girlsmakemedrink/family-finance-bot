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


# ===========================================================================
# Banking app screenshot extraction tests
# ===========================================================================


def test_banking_amounts_with_currency():
    """Should extract amounts followed by ruble symbol."""
    text = "-1500 P\n-844P\n—977,96 P"
    results = extract_all_from_text(text)
    amounts = [r.amount for r in results]
    assert Decimal("1500") in amounts
    assert Decimal("844") in amounts
    assert Decimal("977.96") in amounts


def test_banking_amounts_whole_numbers():
    """Should extract whole-number amounts without decimals."""
    text = "Самокат -1473 P\nСупермаркеты +21\nСамокат —1057Р"
    results = extract_all_from_text(text)
    amounts = [r.amount for r in results]
    assert Decimal("1473") in amounts
    assert Decimal("1057") in amounts


def test_banking_filters_transfers():
    """Should filter transactions followed by 'Между счетами'."""
    text = (
        "Кирилл Андреевич Т. -638 Р\n"
        "Между счетами\n"
        "Самокат -1473 P\n"
        "Супермаркеты"
    )
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("1473")
    assert results[0].description == "Самокат"


def test_banking_filters_transfers_with_blank_lines():
    """Transfer detection should skip blank lines in context."""
    text = (
        "Кирилл Андреевич Т. -586 P\n"
        "\n"
        "Между счетами\n"
        "\n"
        "MONA LISA -4730P\n"
        "Кафе и рестораны"
    )
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("4730")
    assert results[0].description == "MONA LISA"


def test_banking_filters_date_headers():
    """Should skip date header lines like '25 мая -50 000 P'."""
    text = (
        "Вчера, 25 мая -50 000 P\n"
        "24 мая —4090P\n"
        "FOOD HANOI -1540P\n"
        "Кафе и рестораны"
    )
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].description == "FOOD HANOI"


def test_banking_filters_positive_amounts():
    """Should skip positive amounts (income/transfers in)."""
    text = "—50 000 P\n50 000 P\n-1540P"
    results = extract_all_from_text(text)
    amounts = [r.amount for r in results]
    assert Decimal("50000") in amounts
    assert Decimal("1540") in amounts
    assert len(results) == 2


def test_banking_filters_cashback():
    """Should skip cashback lines like '+90 ©'."""
    text = "-1540P\n+90 ©\n-350 P\n18 ©\n-2200P\n+132 ®"
    results = extract_all_from_text(text)
    amounts = [r.amount for r in results]
    assert Decimal("1540") in amounts
    assert Decimal("350") in amounts
    assert Decimal("2200") in amounts
    assert Decimal("90") not in amounts
    assert Decimal("132") not in amounts


def test_banking_extracts_descriptions():
    """Should extract merchant name from text before amount."""
    text = (
        "МУР METROELEKTROTRANS —46Р\n"
        "Транспорт\n"
        "Самокат -1473 P\n"
        "Супермаркеты"
    )
    results = extract_all_from_text(text)
    assert results[0].description == "МУР METROELEKTROTRANS"
    assert results[1].description == "Самокат"


def test_banking_me2me_filtered():
    """Should filter Me2Me transfers."""
    text = (
        "Кирилл Андреевич Т. -1670 Р\n"
        "Запрос денежных средств Me2Me\n"
        "Яндекс.Еда -2193 Р\n"
        "Кафе и рестораны"
    )
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].description == "Яндекс.Еда"


def test_banking_full_screenshot_photo3():
    """Integration test: full OCR text from banking app Photo 3."""
    text = (
        "20 мая -2 576 Р\n"
        "МУР METROELEKTROTRANS —46Р\n"
        "Транспорт\n"
        "Кирилл Андреевич Т. -638 Р\n"
        "Между счетами\n"
        "Самокат -1473 P\n"
        "Супермаркеты\n"
        "Самокат —1057Р\n"
        "Супермаркеты\n"
        "19 мая —5 995,10 Р\n"
        "Самокат -867P\n"
        "Супермаркеты\n"
        "YARATAMVODA -76P\n"
        "Супермаркеты\n"
        "YARATAMVODA -76 P\n"
        "Супермаркеты\n"
        "IP SHALAGINA ТМ. —3 528 Р\n"
        "Зоотовары\n"
        "Яндекс.Еда -1448,10 P\n"
        "Кафе и рестораны"
    )
    results = extract_all_from_text(text)
    amounts = sorted([r.amount for r in results])
    expected = sorted([
        Decimal("46"), Decimal("1473"), Decimal("1057"),
        Decimal("867"), Decimal("76"), Decimal("76"),
        Decimal("3528"), Decimal("1448.10"),
    ])
    assert amounts == expected
    assert all(r.description for r in results)


def test_banking_full_screenshot_photo4():
    """Integration test: full OCR text from banking app Photo 4."""
    text = (
        "18 мая -5 508 Р\n"
        "Кирилл Андреевич Т. -586 P\n"
        "Между счетами\n"
        "MONA LISA -4730P\n"
        "Кафе и рестораны\n"
        "Кирилл Андреевич Т. —227Р\n"
        "Между счетами\n"
        "Самокат —578 P\n"
        "Супермаркеты\n"
        "17мая -5Р\n"
        "Кирилл Андреевич Т. —828 Р\n"
        "Между счетами\n"
        "Кирилл Андреевич Т. -388 P\n"
        "Между счетами\n"
        "Яндекс.Еда -5P\n"
        "Кафе и рестораны"
    )
    results = extract_all_from_text(text)
    amounts = sorted([r.amount for r in results])
    assert amounts == sorted([Decimal("4730"), Decimal("578"), Decimal("5")])
    descs = [r.description for r in results]
    assert "MONA LISA" in descs
    assert "Самокат" in descs
    assert "Яндекс.Еда" in descs


def test_banking_standalone_amounts():
    """Standalone amounts with minus sign should be included."""
    text = "-1500 P\n-844P\n-1020P"
    results = extract_all_from_text(text)
    assert len(results) == 3
    amounts = [r.amount for r in results]
    assert Decimal("1500") in amounts
    assert Decimal("844") in amounts
    assert Decimal("1020") in amounts


def test_banking_standalone_no_sign_skipped():
    """Standalone amounts without minus sign should be skipped."""
    text = "50 000 P\n-1540P"
    results = extract_all_from_text(text)
    assert len(results) == 1
    assert results[0].amount == Decimal("1540")


def test_receipt_mode_fallback():
    """When no currency symbols, should fall back to receipt mode."""
    text = "Молоко 89.00\nХлеб 45.00\nИТОГО 134.00"
    results = extract_all_from_text(text)
    assert len(results) == 3
    total = [r for r in results if r.amount == Decimal("134.00")][0]
    assert total.confidence == 0.8
