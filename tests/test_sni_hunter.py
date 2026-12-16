"""Tests for the SNI whitelist hunter (offline, injected probes only)."""

from __future__ import annotations

from deploy.site.sni_hunter import hunt, tls_probe


def test_hunt_returns_reachable_fastest_first() -> None:
    latency = {
        "a.example": 30,
        "b.example": 10,
        "c.example": 25,
        "d.example": None,  # unreachable
    }

    def fake(host: str, timeout: float) -> tuple[bool, int | None]:
        return (False, None) if latency[host] is None else (True, latency[host])

    result = hunt(["a.example", "b.example", "c.example", "d.example"], probe=fake)
    assert result == ["b.example", "c.example", "a.example"]


def test_hunt_stable_order_on_equal_latency() -> None:
    def fake(host: str, timeout: float) -> tuple[bool, int | None]:
        return (True, 10)

    result = hunt(["x.example", "y.example", "z.example"], probe=fake)
    assert result == ["x.example", "y.example", "z.example"]


def test_hunt_respects_limit() -> None:
    def fake(host: str, timeout: float) -> tuple[bool, int | None]:
        return (True, 1)

    result = hunt(["a", "b", "c", "d", "e"], limit=3, probe=fake)
    assert result == ["a", "b", "c"]


def test_hunt_empty_when_nothing_reachable() -> None:
    def fake(host: str, timeout: float) -> tuple[bool, int | None]:
        return (False, None)

    assert hunt(["a", "b"], probe=fake) == []


def test_tls_probe_rejects_bad_input_without_network() -> None:
    # Empty and NUL hosts must fail fast without opening a socket.
    assert tls_probe("") == (False, None)
    assert tls_probe("bad\x00host") == (False, None)
