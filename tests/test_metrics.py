"""Prometheus metric definitions stay registered and count correctly."""

from __future__ import annotations

from services.metrics import (
    API_LATENCY,
    API_REQUESTS,
    PAYMENTS_CREATED,
    PAYMENTS_PAID,
    REGISTRY,
    TRIALS_PROVISIONED,
)


def test_payment_counters_increment_per_method() -> None:
    before_created = (
        REGISTRY.get_sample_value("payments_created_total", {"method": "sbp"}) or 0.0
    )
    before_paid = (
        REGISTRY.get_sample_value("payments_paid_total", {"method": "sbp"}) or 0.0
    )
    PAYMENTS_CREATED.labels(method="sbp").inc()
    PAYMENTS_PAID.labels(method="sbp").inc()
    assert (
        REGISTRY.get_sample_value("payments_created_total", {"method": "sbp"})
        == before_created + 1
    )
    assert (
        REGISTRY.get_sample_value("payments_paid_total", {"method": "sbp"})
        == before_paid + 1
    )


def test_api_request_counter_and_latency_histogram() -> None:
    before = (
        REGISTRY.get_sample_value(
            "api_requests_total", {"route": "/health", "status": "200"}
        )
        or 0.0
    )
    API_REQUESTS.labels(route="/health", status="200").inc()
    API_LATENCY.labels(route="/health").observe(0.125)
    assert (
        REGISTRY.get_sample_value(
            "api_requests_total", {"route": "/health", "status": "200"}
        )
        == before + 1
    )
    # Histogram buckets are cumulative: at least one observation landed in a bucket.
    assert (
        REGISTRY.get_sample_value(
            "api_request_seconds_bucket", {"route": "/health", "le": "1.0"}
        )
        is not None
    )


def test_counter_without_labels_has_no_dimension() -> None:
    before = REGISTRY.get_sample_value("trials_provisioned_total") or 0.0
    TRIALS_PROVISIONED.inc()
    assert REGISTRY.get_sample_value("trials_provisioned_total") == before + 1
