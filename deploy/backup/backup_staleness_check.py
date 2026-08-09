#!/usr/bin/env python3
"""Alert the bot admin when the family_finance backup archive goes stale.

The backup job died silently on 2026-06-27 and nobody noticed for six weeks --
the archive simply stopped growing. This watchdog turns that silence into a
Telegram message on the project's own admin bot.

Usage:
    backup_staleness_check.py            # alert if stale
    backup_staleness_check.py --dry-run  # print what would be sent, send nothing
    backup_staleness_check.py --force    # treat as stale regardless of age (test)
"""

import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BACKUP_DIR = Path.home() / "backups" / "family_finance"
ENV_FILE = Path.home() / "family_finance_bot" / ".env"
PATTERN = "family_finance_*.db.gz"
MAX_AGE_HOURS = 36  # daily job -> 36h leaves room for one missed run
STATE_FILE = Path.home() / ".cache" / "family_finance_backup_alert.state"
REALERT_AFTER_HOURS = 24  # don't repeat the same alert more than once a day


def read_env(path: Path) -> dict:
    env = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip().strip("'\"")
    return env


def newest_backup():
    files = sorted(BACKUP_DIR.glob(PATTERN), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def send_telegram(token: str, chat_id: str, text: str) -> None:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def should_realert() -> bool:
    if not STATE_FILE.exists():
        return True
    age_h = (time.time() - STATE_FILE.stat().st_mtime) / 3600
    return age_h >= REALERT_AFTER_HOURS


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    force = "--force" in sys.argv

    newest = newest_backup()
    if newest is None:
        age_h = float("inf")
        detail = "в каталоге нет ни одного бэкапа"
    else:
        age_h = (time.time() - newest.stat().st_mtime) / 3600
        detail = f"последний: {newest.name}, возраст {age_h:.1f} ч"

    stale = force or age_h > MAX_AGE_HOURS
    print(f"backup dir: {BACKUP_DIR}")
    print(f"{detail}")
    print(f"порог: {MAX_AGE_HOURS} ч -> {'STALE' if stale else 'OK'}")

    if not stale:
        STATE_FILE.unlink(missing_ok=True)
        return 0

    text = (
        "⚠️ Бэкапы family-finance-bot устарели\n\n"
        f"{detail}\n"
        f"Порог: {MAX_AGE_HOURS} ч.\n\n"
        "Проверить:\n"
        "systemctl list-timers family-finance-backup.timer\n"
        "journalctl -u family-finance-backup.service -n 20"
    )

    if dry_run:
        print("--- DRY RUN, сообщение НЕ отправлено ---")
        print(text)
        return 1

    if not should_realert():
        print("алерт уже отправлен менее суток назад — молчу")
        return 1

    env = read_env(ENV_FILE)
    token = env.get("ADMIN_BOT_TOKEN") or env.get("BOT_TOKEN")
    admins = [a.strip() for a in env.get("ADMIN_USER_IDS", "").split(",") if a.strip()]
    if not token or not admins:
        print("ERROR: нет ADMIN_BOT_TOKEN/ADMIN_USER_IDS в .env", file=sys.stderr)
        return 2

    for chat_id in admins:
        try:
            send_telegram(token, chat_id, text)
            print(f"алерт отправлен -> {chat_id}")
        except Exception as e:  # noqa: BLE001 - watchdog must not crash on send
            print(f"ERROR: не отправлено {chat_id}: {e}", file=sys.stderr)

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(str(time.time()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
