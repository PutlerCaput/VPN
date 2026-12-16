"""Plan four-route subscription delivery without publishing customer credentials.

This is a READ-ONLY, offline planning tool. It does not configure Hiddify,
provision Xray clients, update env files, accept payments or contact servers.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from deploy.four_node.generate import REPO_ROOT, load_inventory


def order_routes(
    routes: list[dict[str, Any]], metrics: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Order routes by live probe metrics: healthy first, then by latency, then
    by packet loss; unreachable (``ok`` false) routes sink to the end."""

    def key(route: dict[str, Any]) -> tuple[int, float, float]:
        m = metrics.get(route["name"]) or metrics.get(str(route["name"]).lower()) or {}
        ok = bool(m.get("ok", True))
        latency = m.get("latency_ms")
        loss = m.get("loss_percent", 0.0)
        latency_value = (
            float(latency) if isinstance(latency, (int, float)) else float("inf")
        )
        loss_value = float(loss) if isinstance(loss, (int, float)) else 0.0
        return (0 if ok else 1, latency_value, loss_value)

    return sorted(routes, key=key)


def subscription_plan(
    inventory: dict[str, str],
    *,
    policy: str = "all-routes",
    metrics: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate an explicit routing policy for the existing Hiddify bot.

    ``metrics`` (route name -> ``{ok, latency_ms, loss_percent}``) reorders the
    route list so dead/slow entries land at the end and clients prefer the
    fastest healthy node.

    Returning these settings does NOT prove that any corresponding VLESS link
    exists upstream or that each NL exit has a registered per-customer UUID.
    """
    routes = [
        {"name": name.upper(), "host": inventory[name], "port": 443}
        for name in ("ru1", "ru2", "nl1", "nl2")
    ]
    if metrics is not None:
        routes = order_routes(routes, metrics)
    base: dict[str, Any] = {
        "config_delivery": "subscription",
        "entry_sharding_enabled": True,
        "entry_sharding_strict": True,
        "entry_shared_hosts": [],
        "expected_routes": routes,
        "requires_per_user_xray_provisioning": True,
        "client_auto_failover_verified": False,
    }
    if policy == "all-routes":
        base.update(
            {
                "entry_segments": {"all-routes": [route["host"] for route in routes]},
                "safety_note": (
                    "The filtered subscription can include all four addresses "
                    "if they are present upstream. Verify client failover."
                ),
            }
        )
    elif policy == "isolated-pairs":
        base.update(
            {
                "entry_segments": {
                    "ru-one": [inventory["ru1"], inventory["nl1"]],
                    "ru-two": [inventory["ru2"], inventory["nl2"]],
                },
                "safety_note": (
                    "Each customer sees only one RU+NL pair. The other pair "
                    "cannot serve as an automatic backup for that customer."
                ),
            }
        )
    else:
        raise ValueError("Unsupported subscription policy")
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument(
        "--policy", choices=("all-routes", "isolated-pairs"), default="all-routes"
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=None,
        help="JSON: route name -> {ok, latency_ms, loss_percent}",
    )
    args = parser.parse_args(argv)
    path = args.inventory.resolve()
    if path == REPO_ROOT or REPO_ROOT in path.parents:
        parser.exit(2, "ERROR: inventory must remain outside the public Git repo\n")
    try:
        inventory = load_inventory(path)
    except (ValueError, OSError):
        parser.exit(2, "ERROR: invalid private inventory; details hidden\n")
    metrics: dict[str, dict[str, Any]] | None = None
    if args.metrics is not None:
        raw: object = json.loads(args.metrics.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            parser.exit(2, "ERROR: metrics must be a JSON object\n")
        metrics = {
            str(name): value if isinstance(value, dict) else {}
            for name, value in raw.items()
        }
    print(
        json.dumps(
            subscription_plan(inventory, policy=args.policy, metrics=metrics), indent=2
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
