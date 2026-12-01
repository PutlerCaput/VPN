"""UptimeRobot integration: external availability monitor for the site.

The API key is a secret: it is read from ``secrets/uptimerobot_api_key.txt``
(never from the repository). UptimeRobot is a third party and must not see the
Hiddify panel path or the bot token, so only the public health endpoint is used.

    python scripts/uptimerobot.py status
    python scripts/uptimerobot.py create
    python scripts/uptimerobot.py keyword <monitor_id>
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = ROOT / "secrets" / "uptimerobot_api_key.txt"
API = "https://api.uptimerobot.com/v2"
HEALTH_URL = "https://app.cyberdefency.com/healthz"
MONITOR_NAME = "Cyberdefency site"


def _token() -> str:
    if not TOKEN_PATH.exists():
        sys.exit(f"UPTIMEROBOT_FAILED: нет файла {TOKEN_PATH}")
    token = TOKEN_PATH.read_text(encoding="utf-8").strip()
    if not token:
        sys.exit("UPTIMEROBOT_FAILED: ключ пуст")
    return token


def _post(method: str, **params: str) -> dict[str, Any]:
    body = urllib.parse.urlencode(
        {"api_key": _token(), "format": "json", **params}
    ).encode()
    request = urllib.request.Request(  # noqa: S310 - fixed https endpoint
        f"{API}/{method}",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310  # nosec B310
        payload = json.loads(response.read().decode())
    if payload.get("stat") != "ok":
        error = payload.get("error", {})
        sys.exit(f"UPTIMEROBOT_FAILED: {error.get('type')} {error.get('message')}")
    return cast(dict[str, Any], payload)


def status() -> int:
    monitors = _post("getMonitors", monitor_types="1")["monitors"]
    print(f"{'id':<12}{'status':<10}{'name':<24}url")
    for monitor in monitors:
        state = {0: "paused", 1: "unknown", 2: "up", 8: "down", 9: "down"}.get(
            monitor["status"], str(monitor["status"])
        )
        print(
            f"{monitor['id']:<12}{state:<10}{monitor['friendly_name']:<24}"
            f"{monitor['url']}"
        )
    return 0


def create() -> int:
    existing = _post("getMonitors", monitor_types="1")["monitors"]
    for monitor in existing:
        if monitor["url"].rstrip("/") == HEALTH_URL.rstrip("/"):
            print(f"UPTIMEROBOT_OK: монитор уже есть, id={monitor['id']}")
            return 0
    created = _post(
        "newMonitor",
        friendly_name=MONITOR_NAME,
        url=HEALTH_URL,
        type="1",  # HTTP(s)
        interval="300",  # 5 minutes
        keyword_type="2",  # exists
        keyword_value='"db": true',
    )
    monitor = created["monitor"]
    keyword(str(monitor["id"]))
    print(f"UPTIMEROBOT_OK: создан монитор id={monitor['id']} url={HEALTH_URL}")
    return 0


def keyword(monitor_id: str) -> int:
    """Require ``"db": true`` in the health body, so a dead database alerts too."""
    _post(
        "editMonitor",
        id=monitor_id,
        keyword_type="2",  # exists
        keyword_value='"db": true',
    )
    print(f"UPTIMEROBOT_OK: монитор {monitor_id} проверяет db")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "create", "keyword"))
    parser.add_argument("monitor_id", nargs="?", help="id for the keyword command")
    args = parser.parse_args()
    if args.command == "status":
        return status()
    if args.command == "create":
        return create()
    if not args.monitor_id:
        sys.exit("UPTIMEROBOT_FAILED: укажите id монитора")
    return keyword(args.monitor_id)


if __name__ == "__main__":
    raise SystemExit(main())
