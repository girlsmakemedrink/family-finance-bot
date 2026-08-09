# Резервное копирование прод-базы

Прод — SQLite `/home/ubuntu/family_finance_bot/family_finance.db` на `ubuntu@92.39.61.98`.

## Что здесь

| Файл | Назначение |
|---|---|
| `backup_family_finance.sh` | снимок БД (sqlite3 backup API, безопасно на живом боте) → gzip в `~/backups/family_finance/`, проверка `integrity_check`, ретеншен |
| `family-finance-backup.{service,timer}` | ежедневный запуск в 03:00 |
| `backup_staleness_check.py` | сторож: если свежего бэкапа нет дольше 36 ч — алерт админу через админ-бота |
| `family-finance-backup-watchdog.{service,timer}` | ежедневная проверка в 09:00 |

## Почему systemd, а не cron

Бэкап **молча умер 27.06.2026** и это заметили только 09.08 — 6 недель без единого снимка.

Причина: строка жила в crontab пользователя `ubuntu`, а этот crontab принадлежит research-проекту `/opt/mex` и переустанавливается целиком (`crontab crontab_vps.txt`). В `crontab_vps.txt` строки бэкапа нет — очередная пересборка её стёрла. В самом crontab есть след такого же инцидента: `# ВОССТАНОВЛЕНО 2026-07-09: строки потерялись при ребилде crontab 2026-07-07`.

Systemd-юниты живут в `/etc/systemd/system/` и пересборкой crontab не затрагиваются. `Persistent=true` догоняет пропущенный запуск после простоя.

**Не возвращать эту задачу в crontab пользователя `ubuntu`** — она там снова погибнет.

## Ретеншен: важная тонкость

Старая версия делала:

```bash
find "$BACKUP_DIR" -name "family_finance_*.db.gz" -mtime +30 -delete
```

После 6-недельного простоя **все** уцелевшие файлы старше 30 дней, поэтому первый же возобновлённый запуск удалил бы всю историю разом. Теперь есть пол: не опускаться ниже `KEEP_MIN=30` свежайших файлов независимо от возраста.

Догэповая история 03.06–27.06 (25 снимков) отложена в `~/backups/family_finance_pregap_2026-06/` — ретеншен туда не смотрит.

## Установка

```bash
scp deploy/backup/backup_family_finance.sh deploy/backup/backup_staleness_check.py vpn:~/
ssh vpn 'chmod +x ~/backup_family_finance.sh ~/backup_staleness_check.py'
scp deploy/backup/*.service deploy/backup/*.timer vpn:/tmp/
ssh vpn 'sudo install -m 644 /tmp/family-finance-backup*.service /tmp/family-finance-backup*.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now family-finance-backup.timer family-finance-backup-watchdog.timer'
```

## Проверка

```bash
ssh vpn 'systemctl list-timers "family-finance-*" --no-pager; tail -3 ~/backups/family_finance/backup.log'
```

Разовый прогон: `sudo systemctl start family-finance-backup.service`.

Сторож без отправки сообщений: `~/backup_staleness_check.py --force --dry-run`.

## Восстановление

```bash
gunzip -c ~/backups/family_finance/family_finance_YYYYMMDD_HHMMSS.db.gz > /tmp/restore.db
# проверить, затем остановить бота и подменить family_finance.db
```
