# Аудит безопасности и качества, декабрь 2026

Объём: весь Python-код проекта (23 751 строка по данным bandit), зависимости,
критичные сценарии аутентификации и оплаты. Динамическое пентестирование
(живые запросы к поднятому API) не проводилось: в локальном `.venv` нет
`aiogram`/`aiohttp`, а `sqlcipher3-binary` не ставится на Windows.

## Инструменты и результат

| Проверка | Результат |
|---|---|
| `bandit -r` (весь код, 23 751 строка) | **0 high**, 5 medium, 1 low |
| `pip-audit -r requirements.txt` | **0 известных уязвимостей** (кроме `sqlcipher3-binary`, его нельзя установить на Windows для проверки) |
| Поиск опасных паттернов (`shell=True`, `os.system`, `eval`, `exec`, `pickle`, `yaml.load`, `__import__`, `marshal`) | **0 совпадений** |
| `ruff check` | чисто |

## Разбор medium-находок bandit (B608 — SQL-инъекции)

Все пять — ложные срабатывания, проверены построчно:

| Место | Обоснование |
|---|---|
| `db/database.py:496` | `PAYMENTS_COLUMNS` — модульная константа, значения через `?` |
| `db/database.py:953, 958` | `column` строится из `role`, проверенного по allowlist `{"inviter","invitee"}` |
| `db/database.py:973, 992` | то же: колонки из allowlist, значения параметризованы |

## Что проверено вручную

| Область | Состояние |
|---|---|
| Подпись вебхуков | `hmac.compare_digest`, CryptoPay — подпись по raw-байтам до JSON, SBP/signature, abuse-токен |
| Аутентификация API | JWT HS256, Telegram `initData` и Login Widget с `hmac.compare_digest` |
| IDOR | идентичность берётся из токена (`request[TELEGRAM_ID_KEY]`), не из параметров |
| Rate limiting | отдельные лимитеры: `/sub` по IP/пользователю/промахам, auth, email-код по IP и адресу, конфиг, сообщения боту |
| HTML-инъекции в Telegram | `html_escape` применяется; username валидируется regex (`sanitize_username`) |
| HTTP-таймауты | все `httpx.AsyncClient` созданы с `timeout=` |
| Блокирующие вызовы в async | `time.sleep` в async-коде не найден |
| SQLite | WAL, `synchronous=NORMAL`, `foreign_keys=ON`, `busy_timeout` |

## Исправлено по итогам

1. **`PRAGMA busy_timeout` 5 → 15 секунд.** Бот и веб-слой пишут в одну базу;
   при коротких всплесках блокировки 5 секунд давали `database is locked` и
   заметные лаги в ответах. 15 секунд перекрывают всплеск, не подвешивая запрос.
2. **`_execute` возвращает `int(cur.rowcount)`** — явное приведение вместо `Any`,
   исключает неожиданный `None` в вызывающем коде.

## Остаток

- Динамический пентест (брутфорс initData, обход rate limit, подделка вебхуков)
  требует окружения с `aiogram`/`aiohttp` — отдельный шаг.
- `sqlcipher3-binary==0.6.0` не проверен `pip-audit` (нет Windows-колеса);
  на Linux-сервере проверку можно повторить.
