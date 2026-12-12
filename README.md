# Cyberdefency

[![CI](https://github.com/PutlerCaput/VPN/actions/workflows/ci.yml/badge.svg)](https://github.com/PutlerCaput/VPN/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/PutlerCaput/VPN)](https://github.com/PutlerCaput/VPN/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](requirements.txt)

Опенсорс-платформа для защищённого доступа по подписке: Telegram-бот, веб-приложения
(PWA / Mini App) и Windows-клиент. Всё в одном репозитории — от продаж и выдачи
доступа до серверных генераторов, бэкапов и мониторинга.

## Скачать клиент

| Платформа | Что внутри | Где взять |
|---|---|---|
| Windows | установщик (~22 МБ, `sing-box`) | [releases.cyberdefency.com](https://releases.cyberdefency.com/cyberdefency-setup.exe) или [Releases](https://github.com/PutlerCaput/VPN/releases/latest) |
| Android | APK (~26 МБ arm64, встроенный Xray-core) | [Releases](https://github.com/PutlerCaput/VPN/releases/latest) |

Windows-клиент проверяет обновления по манифесту
`https://cyberdefency.com/releases/latest.json` (версия, SHA-256 установщика) и ставит
обновление тихо. Сборка установщика и публикация в R2 — автоматически в CI
(`.github/workflows/client-desktop.yml`).

## Сайт

Публичный сайт: **https://cyberdefency.com** (Astro, статический, Cloudflare Workers).
Справочник и инструкции (50+ страниц), тарифы, статус, обработка данных. Деплой —
автоматически в CI (`site-deploy.yml`); на каждый PR поднимается preview
`pr-<номер>.cyberdefency.com` с автоудалением.

Общие возможности клиентов: гео-разделение трафика (российские сайты напрямую, остальное
через туннель), переключение между транспортами при блокировке, разделение трафика по
приложениям, kill switch. Windows дополнительно — мультиплексирование с padding и ECH;
Android — встроенное ядро без внешних процессов и выбор сервера по задержке.

## Что внутри

| Каталог | Назначение |
|---|---|
| `main.py`, `handlers/` | Telegram-бот (aiogram 3): тарифы, оплата, выдача, поддержка, рефералы |
| `webhook_server.py`, `api/` | aiohttp: вебхуки платёжных провайдеров, REST API (JWT), отдача подписок |
| `services/` | интеграции: панель доступа, платежи (ЮKassa, СБП, Stars, крипта), AmneziaWG, failover |
| `db/` | SQLCipher-хранилище, шлюз к внешней базе |
| `pwa/`, `tma/` | React + Vite: веб-кабинет и Telegram Mini App |
| `site/` | публичный сайт (Astro): справка, тарифы, статус — деплой на Cloudflare Workers |
| `client/` | клиенты: Tauri (Windows) и Flutter (Android) — UI, ядро подписок/переключения |
| `deploy/` | генераторы серверных конфигураций, maintenance-таймеры, мониторинг |
| `landing/` | лендинг (FastAPI) |
| `docs/` | архитектура, эксплуатация, бэкапы, юридические материалы |

## Быстрый старт

```bash
cp .env.example .env      # BOT_TOKEN, ADMIN_TELEGRAM_ID, JWT_SECRET, PUBLIC_BASE_URL
mkdir -p secrets          # bot_token.txt, db_key.txt, jwt_secret.txt (см. docker-compose.yml)
docker compose up -d --build
docker compose logs -f bot
```

Локально без Docker: `pip install -r requirements.txt && python main.py`.

## Разработка

```bash
make check              # ruff, mypy, secret scan, bandit, pytest
cd client && node --test   # ядро клиента без зависимостей
```

- `deploy/transports/` — генератор серверных конфигураций, `pytest tests/test_transports_generate.py`.
- `services/failover/` — детектор отклонений и ротатор профилей.
- `landing/` — лендинг и `/api/plans`, `/api/payments`, `pytest tests/test_landing.py`.

Инвентарь, адреса узлов и секреты в Git не коммитятся — см. [AGENTS.md](AGENTS.md).

## Документация

- [docs/README.md](docs/README.md) — индекс
- [docs/SECURITY_AUDIT_2026-12.md](docs/SECURITY_AUDIT_2026-12.md) — аудит и результаты пентеста
- [docs/CODE_SIGNING.md](docs/CODE_SIGNING.md) — подпись Windows-сборки
- [client/BUILD.md](client/BUILD.md) — сборка клиента

## Участие

Issues и pull requests приветствуются. Перед отправкой PR: `make check` и
`./scripts/secret_scan.sh`. Правила работы с кодом и инфраструктурой — в
[AGENTS.md](AGENTS.md).

## Лицензия

[MIT](LICENSE).
