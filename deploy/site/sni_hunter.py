"""Active SNI whitelist hunter for REALITY covers.

Runs from a RU entry node: it TLS-probes candidate host names directly and keeps
the reachable ones (fastest first) so a REALITY handshake can be disguised as a
domain the carrier's "white list" still passes. Nothing here contacts our
servers; it only measures which public hosts answer a TLS 1.3 handshake.

Usage:
  python deploy/site/sni_hunter.py --candidates host1 host2 ... [--limit 8]

The candidates are large RU/CDN domains that a whitelist filter must allow
(Gosuslugi, banks, marketplaces, media CDNs). Output is a JSON list ready to be
fed to the Reality ``serverNames`` / ``target`` fields.
"""

from __future__ import annotations

import argparse
import json
import socket
import ssl
import sys
import time
from collections.abc import Callable

DEFAULT_CANDIDATES = (
    "www.gosuslugi.ru",
    "www.sberbank.ru",
    "www.yandex.ru",
    "www.vk.com",
    "www.ozon.ru",
    "www.wildberries.ru",
    "www.mos.ru",
    "www.cdn-tinkoff.ru",
    "static.ozone.ru",
    "cdn.sberbank.ru",
)

ProbeFn = Callable[[str, float], tuple[bool, int | None]]


def tls_probe(host: str, timeout: float = 5.0) -> tuple[bool, int | None]:
    """(reachable, handshake_ms). A fresh connection per probe, no keep-alive."""
    if not host or not host.strip() or "\x00" in host:
        return (False, None)
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, 443), timeout=timeout) as sock:
            sock.settimeout(timeout)
            with context.wrap_socket(sock, server_hostname=host) as tls:
                started = time.monotonic()
                if tls.version() is None:  # forces the handshake to finish
                    return (False, None)
                elapsed = round((time.monotonic() - started) * 1000)
                return (True, elapsed)
    except (OSError, ssl.SSLError, ValueError):
        return (False, None)


def hunt(
    candidates: list[str],
    *,
    limit: int = 8,
    timeout: float = 5.0,
    probe: ProbeFn = tls_probe,
) -> list[str]:
    """Reachable candidates, fastest first; unreachable ones dropped."""
    scored: list[tuple[int, int, str]] = []
    for order, host in enumerate(candidates):
        ok, ms = probe(host, timeout)
        if ok:
            scored.append((ms if ms is not None else 10**9, order, host))
    # Stable: by latency, then by the original order.
    scored.sort(key=lambda item: (item[0], item[1]))
    return [host for _, _, host in scored[:limit]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", nargs="*", default=list(DEFAULT_CANDIDATES))
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be >= 1")
    reachable = hunt(args.candidates, limit=args.limit, timeout=args.timeout)
    print(json.dumps(reachable, ensure_ascii=False))
    if not reachable:
        sys.stderr.write("sni_hunter: no candidate passed the TLS probe\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
