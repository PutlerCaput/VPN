# Cyberdefency

Telegram-бот + PWA + Mini App для выдачи VPN-доступа (VLESS/REALITY через Hiddify Manager, AmneziaWG). Бэкенд — Python 3.11, клиенты — React/Vite.

## Установка

```bash
# 1. Зависимости окружения: Python 3.11, Docker + Compose
# 2. Настройки
cp .env.example .env          # заполнить BOT_TOKEN, ADMIN_TELEGRAM_ID, HIDDIFY_API_KEY, JWT_SECRET, PUBLIC_BASE_URL
mkdir -p secrets              # положить bot_token.txt, hiddify_api_key.txt, db_key.txt, jwt_secret.txt и др. (см. docker-compose.yml)
```

## Запуск

```bash
docker compose up -d --build     # бот (aiogram + aiohttp) и сайт (Caddy)
docker compose logs -f bot       # проверить старт
```

Локально без Docker: `pip install -r requirements.txt && python main.py` (с заполненным `.env`).

## Тесты

```bash
make check   # ruff, mypy, secret scan, bandit, pytest
```

Архитектура и эксплуатация — в `docs/` (начните с `docs/ARCHITECTURE.md`). Секреты в Git не коммитить.
