"""Plans catalog for the standalone landing page.

The landing is deployed independently of the bot (which needs SQLCipher and
aiosqlite), so it carries its own copy of the tiers instead of importing
``config``. ``DEFAULT_TIERS`` mirrors ``config.TIER_PRICES_RUB``; a CI check in
the bot repository is the place to catch drift.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_TIERS: dict[str, dict[int, int]] = {
    "standard": {1: 299, 2: 549, 3: 799, 4: 999, 5: 1199, 6: 1399},
    "basic": {1: 300, 3: 800, 6: 1500, 12: 2700},
    "complete": {1: 450, 3: 1200, 6: 2200, 12: 4000},
    "prime": {1: 700, 3: 1800, 6: 3500, 12: 6000},
}

TIER_TITLES: dict[str, str] = {
    "standard": "Стандарт",
    "basic": "Базовый",
    "complete": "Полный",
    "prime": "Прайм",
}


@dataclass(frozen=True)
class Plan:
    tier: str
    title: str
    months: int
    price_rub: int


def load_plans(
    tiers: dict[str, dict[int, int]] | None = None,
) -> list[Plan]:
    """Flatten the tier table into a list, ordered by tier then months."""
    source = tiers or DEFAULT_TIERS
    plans: list[Plan] = []
    for tier, months_prices in source.items():
        for months in sorted(months_prices):
            plans.append(
                Plan(
                    tier=tier,
                    title=TIER_TITLES.get(tier, tier),
                    months=months,
                    price_rub=months_prices[months],
                )
            )
    return plans


def find_plan(
    tier: str,
    months: int,
    tiers: dict[str, dict[int, int]] | None = None,
) -> Plan | None:
    for plan in load_plans(tiers):
        if plan.tier == tier and plan.months == months:
            return plan
    return None
