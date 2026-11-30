"""Offline tests for the DPI failover engine: no network, no panel, no model I/O."""

from __future__ import annotations

import asyncio

import pytest

from services.failover import (
    AnomalyEvent,
    EwmaDetector,
    IsolationForestDetector,
    Metrics,
    Rotator,
    Transport,
)

EVENT = AnomalyEvent(
    kind="rst",
    severity=1.0,
    zscore=99.0,
    metrics=Metrics(rst=50.0),
)


def _feed(detector: EwmaDetector, count: int, metrics: Metrics | None = None) -> None:
    sample = metrics or Metrics()
    for _ in range(count):
        assert detector.observe(sample) is None


def test_ewma_returns_none_during_warmup() -> None:
    detector = EwmaDetector(warmup=20)
    _feed(detector, 20)


def test_ewma_flags_rst_spike_after_warmup() -> None:
    detector = EwmaDetector(warmup=20)
    _feed(detector, 25)
    event = detector.observe(Metrics(rst=50.0))
    assert event is not None
    assert event.kind == "rst"
    assert 0.0 < event.severity <= 1.0


def test_ewma_ignores_sub_threshold_noise() -> None:
    detector = EwmaDetector(warmup=5, z_threshold=4.0, min_abs=10.0)
    _feed(detector, 30)
    # A small deviation below ``min_abs`` must not raise an event.
    assert detector.observe(Metrics(rst=1.0)) is None


def test_ewma_tracks_the_most_anomalous_kind() -> None:
    detector = EwmaDetector(warmup=10)
    _feed(detector, 20)
    event = detector.observe(Metrics(tls_timeout=80.0))
    assert event is not None
    assert event.kind == "tls_timeout"


def test_isolation_forest_detector_detects_spike() -> None:
    detector = IsolationForestDetector(warmup=20, window=32)
    _feed(detector, 30)  # type: ignore[arg-type]
    event = detector.observe(Metrics(rst=50.0))
    assert event is not None


def test_rotator_rejects_empty_transport_list() -> None:
    async def apply(_: Transport) -> bool:
        return True

    with pytest.raises(ValueError, match="must not be empty"):
        Rotator([], apply)


def test_rotator_rejects_invalid_max_attempts() -> None:
    transports = [
        Transport("a", "sni-a", 443, "reality", "1.2.3.4"),
        Transport("b", "sni-b", 443, "reality", "1.2.3.4"),
    ]
    with pytest.raises(ValueError, match="max_attempts"):
        Rotator(transports, apply_fn=lambda _: None, max_attempts=5)  # type: ignore[arg-type]


def _transports() -> list[Transport]:
    return [
        Transport("a", "sni-a", 443, "reality", "1.2.3.4"),
        Transport("b", "sni-b", 443, "reality", "1.2.3.4"),
        Transport("c", "sni-c", 443, "reality", "1.2.3.4"),
    ]


def test_rotator_rotates_on_event_and_records_history() -> None:
    applied: list[str] = []

    async def apply(transport: Transport) -> bool:
        applied.append(transport.name)
        return True

    rotator = Rotator(_transports(), apply, cooldown=0.0)
    assert asyncio.run(rotator.rotate(EVENT)) is True
    assert rotator.current.name == "b"
    assert applied == ["b"]
    assert rotator.history[0].from_transport == "a"
    assert rotator.history[0].to_transport == "b"


def test_rotator_cooldown_blocks_second_rotation() -> None:
    async def apply(_: Transport) -> bool:
        return True

    rotator = Rotator(_transports(), apply, cooldown=3600.0)
    assert asyncio.run(rotator.rotate(EVENT)) is True
    assert asyncio.run(rotator.rotate(EVENT)) is False
    assert rotator.current.name == "b"


def test_rotator_tries_next_candidate_when_apply_fails() -> None:
    calls: list[str] = []

    async def apply(transport: Transport) -> bool:
        calls.append(transport.name)
        return transport.name == "c"

    rotator = Rotator(_transports(), apply, cooldown=0.0, max_attempts=3)
    assert asyncio.run(rotator.rotate(EVENT)) is True
    assert rotator.current.name == "c"
    assert calls == ["b", "c"]


def test_rotator_keeps_current_when_every_candidate_fails() -> None:
    async def apply(_: Transport) -> bool:
        return False

    rotator = Rotator(_transports(), apply, cooldown=0.0)
    assert asyncio.run(rotator.rotate(EVENT)) is False
    assert rotator.current.name == "a"
    assert rotator.history == []
