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

## DPI-устойчивость и новые модули

- `deploy/transports/` — генератор мультипротокольного бандла на узел: VLESS+REALITY (443/TCP, uTLS-отпечатки), Trojan+WS (8443/TCP, для CDN), Hysteria2 (443/UDP). Ротация SNI и отпечатков; `pytest tests/test_transports_generate.py`.
- `services/failover/` — детектор аномалий (EWMA + опциональный IsolationForest) и ротатор транспортов с кулдауном; `pytest tests/test_failover.py`.
- `client/` — лёгкий клиент: ядро подписки/фейловера (ES-модули, `cd client && node --test`), минимальный UI и каркас Tauri (сборка требует Rust).
- `landing/` — отдельный FastAPI-сервис: лендинг, `/api/plans`, `/api/payments`; `pytest tests/test_landing.py`, зависимости — `landing/requirements.txt`.

Инвентарь и адреса узлов в Git не коммитятся (см. `AGENTS.md`).

## Тесты

```bash
make check   # ruff, mypy, secret scan, bandit, pytest
```

Архитектура и эксплуатация — в `docs/` (начните с `docs/ARCHITECTURE.md`). Секреты в Git не коммитить.
