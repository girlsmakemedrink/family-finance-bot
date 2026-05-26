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
