#!/bin/bash
# Daily SQLite backup for Family Finance Bot
set -euo pipefail
BOT_DIR="$HOME/family_finance_bot"
DB_FILE="$BOT_DIR/family_finance.db"
BACKUP_DIR="$HOME/backups/family_finance"
mkdir -p "$BACKUP_DIR"
TS="$(date +%Y%m%d_%H%M%S)"
DEST="$BACKUP_DIR/family_finance_$TS.db"
if [ ! -f "$DB_FILE" ]; then
  echo "[$(date)] ERROR: DB not found at $DB_FILE"
  exit 1
fi
# Consistent online snapshot via sqlite3 backup API (safe while bot is running)
python3 - "$DB_FILE" "$DEST" <<PY
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
PY
# Verify the snapshot is readable before it is allowed to count as a backup.
python3 - "$DEST" <<PY
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
    raise SystemExit("integrity_check failed")
c.execute("SELECT COUNT(*) FROM users").fetchone()
c.close()
PY
gzip -f "$DEST"
echo "[$(date)] OK backup: ${DEST}.gz ($(du -h "${DEST}.gz" | cut -f1))"

# Retention: drop backups older than 30 days, but NEVER let the archive fall
# below the newest KEEP_MIN files. Without this floor, a backup resumed after a
# long outage deletes the entire history on its first run (every surviving file
# is >30d old) -- exactly the trap found on 2026-08-09 after the 6-week gap.
KEEP_MIN=30
ls -1t "$BACKUP_DIR"/family_finance_*.db.gz 2>/dev/null | tail -n +$((KEEP_MIN + 1)) |
  while IFS= read -r f; do
    if [ -n "$(find "$f" -mtime +30 -print -quit)" ]; then
      rm -f -- "$f"
    fi
  done
exit 0
