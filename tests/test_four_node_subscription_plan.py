"""Offline subscription policy contract for four independent entry routes."""

from __future__ import annotations

import pytest

from deploy.four_node.plan_subscriptions import order_routes, subscription_plan
from services.sharding import SegmentPlan, filter_subscription

INVENTORY = {
    "ru1": "1.1.1.1",
    "ru2": "8.8.8.8",
    "nl1": "9.9.9.9",
    "nl2": "4.2.2.2",
}


def test_all_routes_policy_filters_to_four_approved_hosts() -> None:
    plan = subscription_plan(INVENTORY)
    assert plan["config_delivery"] == "subscription"
    assert plan["entry_sharding_enabled"] is True
    assert plan["entry_sharding_strict"] is True
    assert plan["requires_per_user_xray_provisioning"] is True
    assert plan["client_auto_failover_verified"] is False
    assert [route["host"] for route in plan["expected_routes"]] == [
        INVENTORY[k] for k in ("ru1", "ru2", "nl1", "nl2")
    ]
    unlisted_host = "203.0.113.10"
    links = "\n".join(
        f"vless://00000000-0000-4000-8000-000000000001@{host}:443?security=reality"
        for host in (*INVENTORY.values(), unlisted_host)
    )
    segments = SegmentPlan.build(
        plan["entry_segments"],
        plan["entry_shared_hosts"],
        strict=plan["entry_sharding_strict"],
    )
    filtered = filter_subscription(links, segments, "all-routes")
    assert filtered is not None
    assert filtered.kept == 4
    assert unlisted_host not in filtered.body


def test_isolated_pairs_never_expose_other_pair() -> None:
    plan = subscription_plan(INVENTORY, policy="isolated-pairs")
    assert plan["entry_sharding_enabled"] is True
    assert plan["entry_shared_hosts"] == []
    segments = SegmentPlan.build(plan["entry_segments"])
    links = "\n".join(
        f"vless://00000000-0000-4000-8000-000000000001@{host}:443?security=reality"
        for host in INVENTORY.values()
    )
    first = filter_subscription(links, segments, "ru-one")
    second = filter_subscription(links, segments, "ru-two")
    assert first is not None
    assert second is not None
    assert first.kept == second.kept == 2
    assert INVENTORY["ru2"] not in first.body
    assert INVENTORY["nl2"] not in first.body
    assert INVENTORY["ru1"] not in second.body
    assert INVENTORY["nl1"] not in second.body


def test_unknown_policy_rejected() -> None:
    with pytest.raises(ValueError, match="Unsupported subscription policy"):
        subscription_plan(INVENTORY, policy="auto-magic")


def test_metrics_reorder_dead_and_slow_to_the_end() -> None:
    metrics = {
        "ru1": {"ok": False},
        "ru2": {"ok": True, "latency_ms": 120},
        "nl1": {"ok": True, "latency_ms": 30},
        "nl2": {"ok": True, "latency_ms": 90},
    }
    plan = subscription_plan(INVENTORY, metrics=metrics)
    hosts = [route["host"] for route in plan["expected_routes"]]
    assert hosts == [
        INVENTORY["nl1"],
        INVENTORY["nl2"],
        INVENTORY["ru2"],
        INVENTORY["ru1"],
    ]
    # all-routes segments list the hosts in the same preferred order.
    assert plan["entry_segments"]["all-routes"] == hosts


def test_order_routes_uses_latency_then_loss() -> None:
    routes = [
        {"name": "A", "host": "a"},
        {"name": "B", "host": "b"},
    ]
    # Lower latency wins regardless of the higher loss.
    by_latency = {
        "A": {"ok": True, "latency_ms": 10, "loss_percent": 5.0},
        "B": {"ok": True, "latency_ms": 40, "loss_percent": 0.0},
    }
    assert [r["name"] for r in order_routes(routes, by_latency)] == ["A", "B"]
    # Equal latency breaks the tie on loss.
    by_loss = {
        "A": {"ok": True, "latency_ms": 20, "loss_percent": 0.0},
        "B": {"ok": True, "latency_ms": 20, "loss_percent": 3.0},
    }
    assert [r["name"] for r in order_routes(routes, by_loss)] == ["A", "B"]
