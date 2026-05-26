# Batch Screenshot Scanning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign screenshot scanning to extract all amounts from an image and let the user add/skip each one individually with its own category and description.

**Architecture:** OCR returns a list of transactions. ConversationHandler iterates through them with per-item add/skip flow.

**Tech Stack:** pytesseract, python-telegram-bot ConversationHandler, SQLAlchemy async

---

### Task 1: Update ai_extractor.py — batch extraction

**Files:**
- Modify: `bot/utils/ai_extractor.py`

- [ ] Replace `extract_from_text` with `extract_all_from_text` returning `List[ExtractedTransaction]`
- [ ] Replace `extract_from_image` with `extract_all_from_image` returning `List[ExtractedTransaction]`
- [ ] Per-line amount extraction with description from surrounding text

### Task 2: Update constants.py — batch messages

**Files:**
- Modify: `bot/utils/constants.py`

- [ ] Add batch-mode messages (found items, per-item, description prompt, summary)
- [ ] Update existing scan messages as needed

### Task 3: Rewrite screenshot.py — batch conversation flow

**Files:**
- Modify: `bot/handlers/screenshot.py`

- [ ] Update ScanData for batch fields (transactions list, current_index, saved/skipped counts)
- [ ] Add new states: CONFIRM_ITEM, ENTER_DESCRIPTION
- [ ] Rewrite scan_receive_photo to use extract_all_from_image
- [ ] Add per-item iteration handlers
- [ ] Add description input handler
- [ ] Show summary after all items processed
- [ ] Update ConversationHandler state machine

### Task 4: Update tests

**Files:**
- Modify: `tests/test_screenshot.py`

- [ ] Update all extract_from_text tests to use extract_all_from_text
- [ ] Add multi-amount extraction tests
- [ ] Update ScanData test for new fields

### Task 5: Lint, format, test

- [ ] Run black formatter
- [ ] Run flake8
- [ ] Run pytest
- [ ] Fix any issues
