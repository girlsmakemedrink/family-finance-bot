# Batch Screenshot Scanning Design

## Summary

Redesign the screenshot scanning feature to always extract **all** amounts from an image (receipt or bank history screenshot) and present them as a batch list. The user processes each amount individually: add with category + description, or skip.

## Architecture

The existing single-amount flow becomes a batch iteration flow. OCR extraction returns a list of `ExtractedTransaction` objects (one per detected amount). The conversation handler iterates through them one by one, letting the user categorize each or skip it. Family is selected once for the entire batch.

## Changes

### `bot/utils/ai_extractor.py`

- New `extract_all_from_text(text) -> List[ExtractedTransaction]`: scans each line for amounts, extracts nearby text as description.
- New `extract_all_from_image(image_bytes) -> List[ExtractedTransaction]`: runs OCR, then `extract_all_from_text`.
- Old `extract_from_text` / `extract_from_image` removed (no other callers).

### `bot/handlers/screenshot.py`

- `ScanData` stores `transactions` list (as dicts), `current_index`, `saved_count`, `skipped_count`.
- New states: `CONFIRM_ITEM` (add/skip per item), `ENTER_DESCRIPTION` (text input for description).
- Flow: photo → OCR → family selection (once) → per-item loop (confirm → category → description → save → next) → summary.

### `bot/utils/constants.py`

- New messages: `MSG_SCAN_FOUND_ITEMS`, `MSG_SCAN_ITEM`, `MSG_SCAN_ENTER_DESCRIPTION`, `MSG_SCAN_SKIP_DESCRIPTION`, `MSG_SCAN_SUMMARY`, `MSG_SCAN_NO_AMOUNTS`.

### Tests

- Update `extract_from_text` tests to use `extract_all_from_text` returning lists.
- Add tests for multi-amount extraction.
- Update `ScanData` test for new fields.
