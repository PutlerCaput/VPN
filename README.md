# Cyberdefency

Telegram-бот и веб-приложение (PWA/TMA) для управления подписками и выдачи доступа к сервису. Бэкенд — Python 3.11, клиенты — React/Vite.

## Установка

```bash
# 1. Зависимости окружения: Python 3.11, Docker + Compose
# 2. Настройки
cp .env.example .env          # заполнить BOT_TOKEN, ADMIN_TELEGRAM_ID, JWT_SECRET, PUBLIC_BASE_URL
mkdir -p secrets              # положить bot_token.txt, db_key.txt, jwt_secret.txt и др. (см. docker-compose.yml)
```

## Запуск

```bash
docker compose up -d --build     # бот (aiogram + aiohttp) и сайт (Caddy)
docker compose logs -f bot       # проверить старт
```

Локально без Docker: `pip install -r requirements.txt && python main.py` (с заполненным `.env`).

## Разработка

- `deploy/transports/` — генератор серверных конфигураций доставки; `pytest tests/test_transports_generate.py`.
- `services/failover/` — детектор отклонений и ротатор профилей с кулдауном; `pytest tests/test_failover.py`.
- `client/` — лёгкий клиент: ядро подписки/переключения (ES-модули, `cd client && node --test`), UI и каркас сборки.
- `landing/` — отдельный FastAPI-сервис: лендинг, `/api/plans`, `/api/payments`; `pytest tests/test_landing.py`.

Инвентарь и адреса узлов в Git не коммитятся (см. `AGENTS.md`).

## Тесты

```bash
make check   # ruff, mypy, secret scan, bandit, pytest
```

Архитектура и эксплуатация — в `docs/`.
