# Деплой Family Finance Bot

Единый гайд по развёртыванию бота в production.

## Содержание

1. [Быстрый старт (Docker Compose)](#быстрый-старт-docker-compose)
2. [Установка на VPS/VDS](#установка-на-vpsvds)
3. [Настройка systemd](#настройка-systemd)
4. [PostgreSQL](#postgresql)
5. [Переменные окружения](#переменные-окружения)
6. [Резервное копирование](#резервное-копирование)
7. [Обновление](#обновление)
8. [Мониторинг и логи](#мониторинг-и-логи)
9. [Решение проблем](#решение-проблем)

---

## Быстрый старт (Docker Compose)

Самый быстрый способ развернуть бота с PostgreSQL.

### Требования

- Docker 20.10+
- Docker Compose 2.0+

### Установка Docker

**Linux (Ubuntu/Debian):**
```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
```

**macOS:**
```bash
brew install --cask docker
```

### Запуск

```bash
# 1. Клонировать репозиторий
git clone <your-repo-url>
cd family-finance-bot

# 2. Настроить переменные окружения
cp .env.example .env
nano .env

# 3. Запустить контейнеры
docker-compose up -d

# 4. Проверить логи
docker-compose logs -f bot

# 5. Проверить статус
docker-compose ps
```

### Управление контейнерами

```bash
# Остановить
docker-compose down

# Перезапустить бота
docker-compose restart bot

# Просмотр логов БД
docker-compose logs -f db

# Войти в контейнер
docker-compose exec bot /bin/bash
```

### Миграции (Docker)

```bash
# Применить миграции
docker-compose exec bot alembic upgrade head

# Создать новую миграцию
docker-compose exec bot alembic revision --autogenerate -m "description"

# Откатить миграцию
docker-compose exec bot alembic downgrade -1
```

### Резервное копирование (Docker)

```bash
# Создать бэкап
docker-compose exec -T db pg_dump -U familybot family_finance | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Восстановить из бэкапа
gunzip < backup_20250115_120000.sql.gz | docker-compose exec -T db psql -U familybot family_finance
```

### Безопасность Docker

- Не публикуйте порт PostgreSQL (5432) наружу в продакшене
- Используйте сильные пароли: `openssl rand -base64 32`
- Регулярно обновляйте образы: `docker-compose pull && docker-compose up -d`

---

## Установка на VPS/VDS

### Требования

- Ubuntu 20.04+ / Debian 11+ / CentOS 8+
- Python 3.11+
- PostgreSQL 13+ (рекомендуется) или SQLite (для разработки)
- root или sudo доступ

### Шаг 1: Подготовка системы

```bash
# Обновление системы
sudo apt update && sudo apt upgrade -y

# Установка зависимостей
sudo apt install -y python3.11 python3.11-venv python3-pip postgresql postgresql-contrib git

# Создание пользователя для бота
sudo useradd -r -m -d /opt/family-finance-bot -s /bin/bash botuser
```

### Шаг 2: Установка PostgreSQL

```bash
# Запуск PostgreSQL
sudo systemctl enable postgresql
sudo systemctl start postgresql

# Создание базы данных
sudo -u postgres psql
```

В psql выполните:

```sql
CREATE DATABASE family_finance;
CREATE USER familybot WITH PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE family_finance TO familybot;
\q
```

Подробнее о настройке PostgreSQL: [POSTGRESQL.md](../POSTGRESQL.md).

### Шаг 3: Установка бота

```bash
# Переключение на пользователя botuser
sudo -u botuser -i

# Клонирование репозитория
cd /opt/family-finance-bot
git clone <your-repo-url> .

# Создание виртуального окружения
python3.11 -m venv venv
source venv/bin/activate

# Установка зависимостей
pip install --upgrade pip
pip install -r requirements.txt

# Для PostgreSQL с Python 3.13+:
pip install "psycopg[binary]>=3.1.0"
# Для Python 3.12 и ниже:
# pip install psycopg2-binary>=2.9.10
```

### Шаг 4: Конфигурация

```bash
cp .env.example .env
nano .env
```

Обязательно заполните:

```env
BOT_TOKEN=your_bot_token_from_botfather
ADMIN_BOT_TOKEN=your_admin_bot_token_from_botfather
DATABASE_URL=postgresql://familybot:your_secure_password@localhost:5432/family_finance
DEBUG=False
LOG_LEVEL=INFO
ADMIN_USER_IDS=123456789,987654321
```

### Шаг 5: Применение миграций

```bash
alembic upgrade head
```

---

## Настройка systemd

Бот поставляется с двумя service-файлами: основной бот и admin-бот.

### Установка service

```bash
# Выйти из пользователя botuser (если вошли)
exit

# Скопировать service-файлы
sudo cp /opt/family-finance-bot/family-finance-bot.service /etc/systemd/system/
sudo cp /opt/family-finance-bot/family-finance-admin-bot.service /etc/systemd/system/

# Перезагрузить systemd
sudo systemctl daemon-reload

# Включить автозапуск
sudo systemctl enable family-finance-bot
sudo systemctl enable family-finance-admin-bot

# Запустить
sudo systemctl start family-finance-bot
sudo systemctl start family-finance-admin-bot

# Проверить статус
sudo systemctl status family-finance-bot
```

### Управляющие скрипты

В репозитории есть готовые скрипты:

```bash
./START_BOT.sh      # Запустить бота
./STOP_BOT.sh       # Остановить бота
./RESTART_BOT.sh    # Перезапустить бота
./STATUS_BOT.sh     # Проверить статус
./VIEW_LOGS.sh      # Посмотреть логи
```

Скрипты автоматически определяют метод запуска (systemd/Docker/screen).

### Настройка логов

```bash
# Создание директории для логов
sudo mkdir -p /opt/family-finance-bot/logs
sudo chown botuser:botuser /opt/family-finance-bot/logs
```

### Настройка logrotate

Создайте `/etc/logrotate.d/family-finance-bot`:

```
/opt/family-finance-bot/logs/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 0644 botuser botuser
    sharedscripts
    postrotate
        systemctl reload family-finance-bot > /dev/null 2>&1 || true
    endscript
}
```

---

## PostgreSQL

Подробное руководство по настройке PostgreSQL: [POSTGRESQL.md](../POSTGRESQL.md).

### Примеры DATABASE_URL

```env
# SQLite (только для разработки)
DATABASE_URL=sqlite+aiosqlite:///./family_finance.db

# PostgreSQL с psycopg (Python 3.13+)
DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/dbname

# PostgreSQL с psycopg2 (Python 3.12 и ниже)
DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/dbname

# PostgreSQL в Docker
DATABASE_URL=postgresql://familybot:password@db:5432/family_finance
```

---

## Переменные окружения

Пример конфигурации: [.env.example](../.env.example).

### Обязательные

| Переменная | Описание | Пример |
|------------|----------|--------|
| `BOT_TOKEN` | Токен бота от BotFather | `123456:ABC-DEF...` |

### Опциональные

| Переменная | Описание | По умолчанию |
|------------|----------|--------------|
| `ADMIN_BOT_TOKEN` | Токен admin-бота | — |
| `DATABASE_URL` | URL подключения к БД | `sqlite+aiosqlite:///./family_finance.db` |
| `DEBUG` | Режим отладки | `False` |
| `LOG_LEVEL` | Уровень логирования | `INFO` |
| `ADMIN_USER_IDS` | ID администраторов (через запятую) | пусто |
| `DB_USER` | Пользователь PostgreSQL (Docker) | `familybot` |
| `DB_PASSWORD` | Пароль PostgreSQL (Docker) | — |
| `DB_NAME` | Имя базы данных (Docker) | `family_finance` |
| `DB_PORT` | Порт PostgreSQL (Docker) | `5432` |

---

## Резервное копирование

### Автоматический бэкап (systemd/VPS)

Создайте скрипт `/opt/family-finance-bot/backup.sh`:

```bash
#!/bin/bash
BACKUP_DIR="/opt/backups/family-finance-bot"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

# Бэкап базы данных PostgreSQL
pg_dump -U familybot family_finance | gzip > "$BACKUP_DIR/db_$DATE.sql.gz"

# Бэкап .env
cp /opt/family-finance-bot/.env "$BACKUP_DIR/env_$DATE"

# Удаление старых бэкапов (старше 30 дней)
find "$BACKUP_DIR" -name "db_*.sql.gz" -mtime +30 -delete
find "$BACKUP_DIR" -name "env_*" -mtime +30 -delete

echo "Backup completed: $DATE"
```

Добавьте в crontab:

```bash
sudo crontab -e
# Добавьте строку:
0 2 * * * /opt/family-finance-bot/backup.sh >> /var/log/family-finance-backup.log 2>&1
```

### Бэкап (Docker)

```bash
# Создать бэкап
docker-compose exec -T db pg_dump -U familybot family_finance | gzip > ./backups/db_$(date +%Y%m%d_%H%M%S).sql.gz

# Восстановить из бэкапа
gunzip < ./backups/db_20231215_120000.sql.gz | docker-compose exec -T db psql -U familybot family_finance
```

---

## Обновление

### С systemd

```bash
# Переключиться на пользователя botuser
sudo -u botuser -i
cd /opt/family-finance-bot

# Получить обновления
git pull

# Активировать виртуальное окружение
source venv/bin/activate

# Обновить зависимости
pip install -r requirements.txt --upgrade

# Применить миграции
alembic upgrade head

# Выйти из botuser
exit

# Перезапустить бота
sudo systemctl restart family-finance-bot
sudo systemctl restart family-finance-admin-bot

# Проверить статус
sudo systemctl status family-finance-bot
```

### С Docker

```bash
cd /opt/family-finance-bot

# Получить обновления
git pull

# Пересобрать и перезапустить
docker-compose down
docker-compose build
docker-compose up -d

# Проверить логи
docker-compose logs -f bot
```

---

## Мониторинг и логи

### Просмотр логов (systemd)

```bash
# Все логи
sudo journalctl -u family-finance-bot

# Последние 100 строк
sudo journalctl -u family-finance-bot -n 100

# В реальном времени
sudo journalctl -u family-finance-bot -f

# Только ошибки
sudo journalctl -u family-finance-bot -p err

# С момента сегодня
sudo journalctl -u family-finance-bot --since today
```

### Просмотр файлов логов

```bash
# Основной лог
tail -f /opt/family-finance-bot/logs/bot.log

# Только ошибки
tail -f /opt/family-finance-bot/logs/errors.log

# Поиск в логах
grep "ERROR" /opt/family-finance-bot/logs/bot.log
```

### Мониторинг Docker

```bash
# Статус контейнеров
docker-compose ps

# Использование ресурсов
docker stats

# Проверка healthcheck
docker inspect --format='{{.State.Health.Status}}' family_finance_bot
```

### Настройка безопасности

```bash
# Firewall: открыть только необходимые порты
sudo ufw allow ssh
sudo ufw enable
# sudo ufw allow 5432/tcp  # Только если PostgreSQL доступен извне

# Регулярные обновления системы
sudo apt update && sudo apt upgrade -y
```

---

## Решение проблем

### Бот не запускается

```bash
# Проверить логи
sudo journalctl -u family-finance-bot -n 50

# Проверить конфигурацию
sudo -u botuser -i
cd /opt/family-finance-bot
source venv/bin/activate
python -c "from config.settings import settings; print(settings.BOT_TOKEN[:10])"
```

### Проблемы с базой данных

```bash
# Проверить подключение к PostgreSQL
sudo -u botuser psql -U familybot -d family_finance -h localhost

# Проверить миграции
sudo -u botuser -i
cd /opt/family-finance-bot
source venv/bin/activate
alembic current
alembic history
```

### Ошибки миграции

```bash
# Откатить последнюю миграцию
alembic downgrade -1

# Применить снова
alembic upgrade head
```

### Бот не запускается (Docker)

```bash
# Проверить логи
docker-compose logs bot

# Проверить переменные окружения
docker-compose exec bot env | grep BOT_TOKEN

# Перезапустить БД
docker-compose restart db
docker-compose restart bot
```

---

## Дополнительные материалы

- [README.md](../README.md) — основная документация
- [QUICKSTART.md](../QUICKSTART.md) — быстрый старт для разработки
- [POSTGRESQL.md](../POSTGRESQL.md) — детальная настройка PostgreSQL
- [DATABASE_MODELS.md](../DATABASE_MODELS.md) — модели базы данных
