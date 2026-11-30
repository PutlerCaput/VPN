"""Offline tests for the landing page and billing API."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from landing.app import create_app
from landing.catalog import DEFAULT_TIERS, find_plan, load_plans


class FakeCreator:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int]] = []

    async def create(self, *, payment_id: str, amount_rub: int, months: int) -> str:
        self.calls.append((payment_id, amount_rub, months))
        return f"https://pay.example/{payment_id}"


def test_catalog_flattens_every_tier_and_month() -> None:
    plans = load_plans()
    assert len(plans) == sum(len(months) for months in DEFAULT_TIERS.values())
    assert all(plan.price_rub > 0 for plan in plans)
    assert all(plan.months >= 1 for plan in plans)


def test_find_plan_matches_and_misses() -> None:
    plan = find_plan("basic", 3)
    assert plan is not None
    assert plan.price_rub == 800
    assert plan.title == "Базовый"
    assert find_plan("basic", 2) is None
    assert find_plan("unknown", 1) is None


def test_index_serves_the_landing_page() -> None:
    response = TestClient(create_app()).get("/")
    assert response.status_code == 200
    assert "VPN" in response.text
    assert "/api/plans" in response.text


def test_health_endpoint() -> None:
    response = TestClient(create_app()).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plans_endpoint_matches_catalog() -> None:
    data: list[dict[str, Any]] = TestClient(create_app()).get("/api/plans").json()
    assert len(data) == len(load_plans())
    assert {"tier", "title", "months", "price_rub"} <= set(data[0])


def test_payments_uses_the_injected_creator() -> None:
    creator = FakeCreator()
    client = TestClient(create_app(payment_creator=creator))
    response = client.post("/api/payments", json={"tier": "basic", "months": 3})
    assert response.status_code == 200
    data = response.json()
    assert data["confirmation_url"].startswith("https://pay.example/")
    assert creator.calls == [(data["payment_id"], 800, 3)]


def test_payments_rejects_an_unknown_plan() -> None:
    client = TestClient(create_app(payment_creator=FakeCreator()))
    response = client.post("/api/payments", json={"tier": "basic", "months": 2})
    assert response.status_code == 400


def test_payments_rejects_a_non_numeric_months_value() -> None:
    client = TestClient(create_app(payment_creator=FakeCreator()))
    response = client.post("/api/payments", json={"tier": "basic", "months": "x"})
    assert response.status_code == 400


def test_payments_reports_unconfigured_creator() -> None:
    client = TestClient(create_app())
    response = client.post("/api/payments", json={"tier": "basic", "months": 3})
    assert response.status_code == 503
