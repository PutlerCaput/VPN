# Landing — subscription page + billing API

A standalone FastAPI service: a Tailwind landing page, a plans API, and a
payment-creation API. It is deployed **independently of the bot** (which needs
SQLCipher/aiosqlite), so it carries its own copy of the tariff table.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Tailwind landing page (plans grid, «Купить») |
| GET | `/api/health` | liveness |
| GET | `/api/plans` | flattened plans (`tier`, `title`, `months`, `price_rub`) |
| POST | `/api/payments` | `{tier, months}` → `{payment_id, confirmation_url}` |

## Catalog

`catalog.DEFAULT_TIERS` mirrors `config.TIER_PRICES_RUB`. The landing does not
import `config` (that pulls SQLCipher/aiosqlite); a CI check in the bot repo is
where drift between the two tables should be caught.

## Run

```sh
pip install -r landing/requirements.txt
uvicorn landing.app:app --host 127.0.0.1 --port 8090
```

## Wiring payments

`create_app(payment_creator=...)` takes any object with
`async create(payment_id, amount_rub, months) -> confirmation_url`. Production
passes an adapter around `services.yookassa.YooKassaClient`:

```python
from landing.app import create_app
from services.yookassa import YooKassaClient


async def create(payment_id, amount_rub, months):
    payment = await client.create_payment(
        payment_id=payment_id, amount_rub=amount_rub, months=months, email=None
    )
    return payment.confirmation_url


app = create_app(payment_creator=SimpleNamespace(create=create))
```

With no creator, `/api/payments` returns `503`; the landing still serves.
Crediting the subscription stays the bot's responsibility (its webhook already
confirms the payment against the YooKassa API).

## Tests

```sh
pytest tests/test_landing.py --noconftest
```

9 tests: catalog flatten/find, landing HTML, health, plans, and the payment
endpoint with an injected fake creator (success, unknown plan, bad months,
unconfigured).
