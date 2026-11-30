"""Rotate transport / SNI / endpoint after the detector reports blocking.

The rotator is transport-agnostic: it holds an ordered list of available
:class:`Transport` profiles and an injected async ``apply_fn`` that installs a
profile (the real implementation calls the Hiddify admin API and ``sync-configs``).
This keeps the rotation policy unit-testable without a panel.

A rotation is attempted only when the cooldown has elapsed, and it walks at most
``max_attempts`` candidates; if every ``apply_fn`` call fails the active profile
is left untouched (the apply is expected to be atomic).
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .detector import AnomalyEvent

ApplyFn = Callable[["Transport"], Awaitable[bool]]


@dataclass(frozen=True)
class Transport:
    """One client-facing profile the rotator can activate."""

    name: str
    sni: str
    port: int
    kind: str
    endpoint: str


@dataclass(frozen=True)
class RotationRecord:
    from_transport: str | None
    to_transport: str
    event_kind: str
    timestamp: float


class Rotator:
    def __init__(
        self,
        transports: list[Transport],
        apply_fn: ApplyFn,
        *,
        cooldown: float = 300.0,
        max_attempts: int = 3,
        history: int = 50,
    ) -> None:
        if not transports:
            raise ValueError("transports must not be empty")
        if cooldown < 0.0:
            raise ValueError("cooldown must be >= 0")
        if not 1 <= max_attempts <= len(transports):
            raise ValueError("max_attempts must be within 1..len(transports)")
        names = [transport.name for transport in transports]
        if len(set(names)) != len(names):
            raise ValueError("transport names must be unique")
        self.transports = list(transports)
        self.apply_fn = apply_fn
        self.cooldown = cooldown
        self.max_attempts = max_attempts
        self._index = 0
        self._last_rotation = float("-inf")
        self._history: deque[RotationRecord] = deque(maxlen=history)

    @property
    def current(self) -> Transport:
        return self.transports[self._index]

    @property
    def history(self) -> list[RotationRecord]:
        return list(self._history)

    async def rotate(self, event: AnomalyEvent) -> bool:
        """Try to move to a fresh profile; ``True`` only if one was installed."""
        now = time.monotonic()
        if now - self._last_rotation < self.cooldown:
            return False
        start = self._index
        previous = self.transports[start]
        attempts = min(self.max_attempts, len(self.transports) - 1)
        for offset in range(1, attempts + 1):
            candidate = self.transports[(start + offset) % len(self.transports)]
            if await self.apply_fn(candidate):
                self._index = (start + offset) % len(self.transports)
                self._last_rotation = now
                self._history.append(
                    RotationRecord(
                        from_transport=previous.name,
                        to_transport=candidate.name,
                        event_kind=event.kind,
                        timestamp=now,
                    )
                )
                return True
        return False
