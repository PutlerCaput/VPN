"""Standalone landing page + billing API (FastAPI).

The payment creator is injected so the app can be tested without YooKassa:
production passes an adapter around ``services.yookassa.YooKassaClient``.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Protocol

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from .catalog import find_plan, load_plans

STATIC = Path(__file__).resolve().parent / "static"


class PaymentCreator(Protocol):
    """Creates a payment and returns the URL the buyer should open."""

    async def create(self, *, payment_id: str, amount_rub: int, months: int) -> str: ...


def create_app(*, payment_creator: PaymentCreator | None = None) -> FastAPI:
    app = FastAPI(title="VPN landing", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/plans")
    async def plans() -> list[dict[str, Any]]:
        return [
            {
                "tier": plan.tier,
                "title": plan.title,
                "months": plan.months,
                "price_rub": plan.price_rub,
            }
            for plan in load_plans()
        ]

    @app.post("/api/payments")
    async def payments(payload: dict[str, Any]) -> dict[str, str]:
        try:
            months = int(payload.get("months", 0))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="invalid months") from None
        plan = find_plan(str(payload.get("tier", "")), months)
        if plan is None:
            raise HTTPException(status_code=400, detail="unknown plan")
        if payment_creator is None:
            raise HTTPException(status_code=503, detail="payments are not configured")
        payment_id = str(uuid.uuid4())
        url = await payment_creator.create(
            payment_id=payment_id, amount_rub=plan.price_rub, months=months
        )
        return {"payment_id": payment_id, "confirmation_url": url}

    return app


app = create_app()
