"""ML-based failover: detect TSPU blocking from transport-health metrics.

The detector turns a stream of per-transport measurements into ``AnomalyEvent``
objects. Two implementations are provided:

* :class:`EwmaDetector` — pure Python EWMA mean/variance + z-score; deterministic,
  always available, and used as the safe fallback.
* :class:`IsolationForestDetector` — wraps the EWMA detector and adds a
  ``scikit-learn`` IsolationForest score when the optional dependency is
  installed. It never raises if ``scikit-learn`` is missing: it simply delegates
  to the EWMA detector.

Metrics are deliberately transport-agnostic so the same engine serves REALITY,
Trojan-WS and Hysteria2 probes.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

KINDS = ("rst", "loss", "tls_timeout", "sni_throttle")


def _new_forest(contamination: float, random_state: int) -> Any | None:
    """Return an unfitted IsolationForest, or ``None`` when scikit-learn is absent."""
    try:
        from sklearn.ensemble import IsolationForest
    except ImportError:  # pragma: no cover - exercised only without scikit-learn
        return None
    return IsolationForest(contamination=contamination, random_state=random_state)


@dataclass(frozen=True)
class Metrics:
    """One transport-health sample; every value is non-negative."""

    rst: float = 0.0
    loss: float = 0.0
    tls_timeout: float = 0.0
    sni_throttle: float = 0.0

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.rst, self.loss, self.tls_timeout, self.sni_throttle)


@dataclass(frozen=True)
class AnomalyEvent:
    """A detected deviation; ``severity`` is clamped to ``0..1``."""

    kind: str
    severity: float
    zscore: float
    metrics: Metrics


class EwmaDetector:
    """EWMA mean/variance z-score detector.

    A sample is anomalous when a metric's z-score exceeds ``z_threshold`` *and*
    the absolute deviation is above ``min_abs`` (guards against noise when the
    baseline is exactly zero). The first ``warmup`` samples only seed the
    baseline.
    """

    def __init__(
        self,
        *,
        alpha: float = 0.2,
        z_threshold: float = 4.0,
        warmup: int = 20,
        min_abs: float = 1.0,
    ) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be within (0, 1]")
        if z_threshold <= 0.0:
            raise ValueError("z_threshold must be positive")
        if warmup < 1:
            raise ValueError("warmup must be >= 1")
        self.alpha = alpha
        self.z_threshold = z_threshold
        self.warmup = warmup
        self.min_abs = min_abs
        self._mean = dict.fromkeys(KINDS, 0.0)
        self._var = dict.fromkeys(KINDS, 0.0)
        self._samples = 0

    def _zscore(self, kind: str, value: float) -> float:
        mean = self._mean[kind]
        variance = self._var[kind]
        deviation = value - mean
        if variance <= 1e-9:
            return math.inf if deviation > 1e-9 else 0.0
        return deviation / math.sqrt(variance)

    def _update(self, kind: str, value: float) -> None:
        mean = self._mean[kind]
        self._mean[kind] = self.alpha * value + (1.0 - self.alpha) * mean
        deviation = value - mean
        self._var[kind] = (
            self.alpha * deviation * deviation + (1.0 - self.alpha) * self._var[kind]
        )

    def observe(self, metrics: Metrics) -> AnomalyEvent | None:
        """Feed one sample; return the first anomaly or ``None``."""
        sample = dict(zip(KINDS, metrics.as_tuple(), strict=True))
        event: AnomalyEvent | None = None
        if self._samples >= self.warmup:
            for kind in KINDS:
                value = sample[kind]
                z = self._zscore(kind, value)
                if z >= self.z_threshold and value - self._mean[kind] >= self.min_abs:
                    severity = min(1.0, (z - self.z_threshold) / self.z_threshold + 0.5)
                    event = AnomalyEvent(
                        kind=kind, severity=severity, zscore=z, metrics=metrics
                    )
                    break
        for kind in KINDS:
            self._update(kind, sample[kind])
        self._samples += 1
        return event


class IsolationForestDetector:
    """EWMA detector plus an optional IsolationForest ensemble score.

    When ``scikit-learn`` is importable and at least ``window`` samples have
    been seen, the model is refit on the rolling window and new samples are
    scored. The EWMA detector remains authoritative for "was it anomalous";
    the forest only raises ``severity`` for multi-metric outliers.
    """

    def __init__(
        self,
        *,
        window: int = 64,
        contamination: float = 0.1,
        random_state: int = 0,
        alpha: float = 0.2,
        z_threshold: float = 4.0,
        warmup: int = 20,
        min_abs: float = 1.0,
    ) -> None:
        self._ewma = EwmaDetector(
            alpha=alpha, z_threshold=z_threshold, warmup=warmup, min_abs=min_abs
        )
        self._window: deque[tuple[float, float, float, float]] = deque(maxlen=window)
        self._window_size = window
        self._contamination = contamination
        self._random_state = random_state
        self._model: Any | None = None

    def observe(self, metrics: Metrics) -> AnomalyEvent | None:
        sample = metrics.as_tuple()
        event = self._ewma.observe(metrics)
        self._window.append(sample)
        if len(self._window) < self._window_size:
            return event
        if event is not None:
            return event
        forest = self._fit()
        if forest is None:
            return None
        score = self._score(forest, sample)
        if score < self._contamination:
            return None
        return AnomalyEvent(
            kind="multivariate",
            severity=min(1.0, 1.0 - score),
            zscore=0.0,
            metrics=metrics,
        )

    def _fit(self) -> Any | None:
        if self._model is None:
            self._model = _new_forest(self._contamination, self._random_state)
            if self._model is None:
                return None
            self._model.fit(list(self._window))
        return self._model

    def _score(self, forest: Any, sample: tuple[float, float, float, float]) -> float:
        # ``decision_function`` < 0 means outlier; normalise to 0..1 where 1 is
        # the most anomalous.
        raw = float(forest.decision_function([sample])[0])
        return max(0.0, min(1.0, 0.5 - raw))
