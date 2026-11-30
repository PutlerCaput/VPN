"""Check that a cover host can serve as a REALITY target from this machine.

REALITY is picky about its target: the target has to answer TLS 1.3 with
HTTP/2 (ALPN) and X25519, be reachable from the exit node, and complete the
handshake the way Xray relays it. TLS readiness alone is not enough: today
`www.gosuslugi.ru` passes every plain TLS test but makes REALITY fail with
"tls: invalid server key share".

    python3 deploy/layered/check_cover.py www.microsoft.com
    python3 deploy/layered/check_cover.py ya.ru --xray /usr/local/bin/xray

Run it on the exit node that will serve REALITY: the target is dialed from
there, not from the client. The last check starts a throwaway Xray server and
client on loopback high ports, pushes one HTTPS request through the tunnel and
removes the temporary directory. Nothing secret is printed.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shutil
import socket
import ssl
import subprocess  # nosec B404
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

HOSTNAME = re.compile(r"^(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")
KEY = re.compile(r"^[A-Za-z0-9_-]{43}$")
PROBE_URL = "https://example.com/"


class CoverError(Exception):
    """The cover host cannot serve as a REALITY target."""


def tls_probe(host: str, port: int = 443) -> tuple[str, str | None]:
    context = ssl.create_default_context()
    context.set_alpn_protocols(["h2", "http/1.1"])
    try:
        with (
            socket.create_connection((host, port), timeout=10) as raw,
            context.wrap_socket(raw, server_hostname=host) as tls,
        ):
            return tls.version() or "", tls.selected_alpn_protocol()
    except (OSError, ssl.SSLError) as exc:
        raise CoverError(f"TLS handshake with {host}:{port} failed: {exc}") from exc


def x25519_probe(host: str, port: int = 443) -> bool | None:
    """Ask OpenSSL for the X25519 group; None when OpenSSL is unavailable."""
    openssl = shutil.which("openssl")
    if openssl is None:
        return None
    completed = subprocess.run(  # noqa: S603  # nosec B603
        [
            openssl,
            "s_client",
            "-connect",
            f"{host}:{port}",
            "-servername",
            host,
            "-tls1_3",
            "-groups",
            "X25519",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
        stdin=subprocess.DEVNULL,
    )
    output = completed.stdout + completed.stderr
    if "X25519" not in output:
        return False
    return "alert" not in output.lower() or "X25519" in output


def x25519_keypair(xray: str) -> tuple[str, str]:
    completed = subprocess.run(  # noqa: S603  # nosec B603
        [xray, "x25519"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    private = re.search(r"(?mi)^Private(?:Key| key):\s*(\S+)\s*$", completed.stdout)
    public = re.search(
        r"(?mi)^(?:Password(?: \(PublicKey\))?|Public(?:Key| key)):\s*(\S+)\s*$",
        completed.stdout,
    )
    if private is None or public is None:
        raise CoverError("unexpected output from 'xray x25519'")
    for value in (private.group(1), public.group(1)):
        if not KEY.fullmatch(value):
            raise CoverError("invalid X25519 key encoding from Xray")
    return private.group(1), public.group(1)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_port(port: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.1)
    raise CoverError(f"port {port} did not open in time")


def server_config(
    cover: str, port: int, private: str, user: str, sid: str
) -> dict[str, Any]:
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": "probe",
                "listen": "127.0.0.1",
                "port": port,
                "protocol": "vless",
                "settings": {
                    "clients": [{"id": user, "flow": "xtls-rprx-vision"}],
                    "decryption": "none",
                },
                "streamSettings": {
                    "network": "raw",
                    "security": "reality",
                    "realitySettings": {
                        "show": False,
                        "target": f"{cover}:443",
                        "xver": 0,
                        "serverNames": [cover],
                        "privateKey": private,
                        "shortIds": [sid],
                    },
                },
            }
        ],
        "outbounds": [{"protocol": "freedom"}],
    }


def client_config(
    cover: str, server_port: int, socks_port: int, public: str, user: str, sid: str
) -> dict[str, Any]:
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": "socks",
                "listen": "127.0.0.1",
                "port": socks_port,
                "protocol": "socks",
                "settings": {"udp": False},
            }
        ],
        "outbounds": [
            {
                "tag": "probe",
                "protocol": "vless",
                "settings": {
                    "vnext": [
                        {
                            "address": "127.0.0.1",
                            "port": server_port,
                            "users": [
                                {
                                    "id": user,
                                    "encryption": "none",
                                    "flow": "xtls-rprx-vision",
                                }
                            ],
                        }
                    ]
                },
                "streamSettings": {
                    "network": "raw",
                    "security": "reality",
                    "realitySettings": {
                        "serverName": cover,
                        "fingerprint": "firefox",
                        "publicKey": public,
                        "shortId": sid,
                        "spiderX": "/",
                    },
                },
            }
        ],
    }


def reality_roundtrip(xray: str, cover: str) -> None:
    curl = shutil.which("curl")
    if curl is None:
        raise CoverError("curl is required for the REALITY round-trip check")
    directory = Path(tempfile.mkdtemp(prefix="cover-check-"))
    processes: list[subprocess.Popen[str]] = []
    try:
        private, public = x25519_keypair(xray)
        user = str(uuid.uuid4())
        sid = secrets.token_hex(8)
        server_port, socks_port = free_port(), free_port()
        (directory / "server.json").write_text(
            json.dumps(server_config(cover, server_port, private, user, sid)),
            encoding="utf-8",
        )
        (directory / "client.json").write_text(
            json.dumps(
                client_config(cover, server_port, socks_port, public, user, sid)
            ),
            encoding="utf-8",
        )
        server = subprocess.Popen(  # noqa: S603  # nosec B603
            [xray, "run", "-c", str(directory / "server.json")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        processes.append(server)
        wait_port(server_port)
        client = subprocess.Popen(  # noqa: S603  # nosec B603
            [xray, "run", "-c", str(directory / "client.json")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        processes.append(client)
        wait_port(socks_port)
        completed = subprocess.run(  # noqa: S603  # nosec B603
            [
                curl,
                "-sS",
                "--max-time",
                "20",
                "--socks5-hostname",
                f"127.0.0.1:{socks_port}",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                PROBE_URL,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        code = completed.stdout.strip()
        if completed.returncode != 0 or not code.isdigit() or int(code) == 0:
            detail = (completed.stderr or "no HTTP answer").strip().splitlines()
            raise CoverError(f"REALITY round-trip failed: {detail[-1]}")
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        shutil.rmtree(directory, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cover", help="host name used as the REALITY target")
    parser.add_argument("--xray", default="xray", help="trusted Xray CLI on PATH")
    parser.add_argument(
        "--plain-only",
        action="store_true",
        help="skip the REALITY round-trip (no Xray binary needed)",
    )
    args = parser.parse_args()

    cover = args.cover.strip().lower()
    if not HOSTNAME.fullmatch(cover):
        parser.exit(2, "COVER_CHECK_FAIL: not a host name\n")

    try:
        version, alpn = tls_probe(cover)
        if version != "TLSv1.3":
            raise CoverError(f"{cover} answers {version or 'no TLS'}, not TLS 1.3")
        if alpn != "h2":
            raise CoverError(f"{cover} does not negotiate h2 (ALPN: {alpn or 'none'})")
        group = x25519_probe(cover)
        if group is False:
            raise CoverError(f"{cover} does not agree on X25519")
        if not args.plain_only:
            reality_roundtrip(args.xray, cover)
    except (CoverError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"COVER_CHECK_FAIL: {exc}\n")

    group_note = {True: "yes", False: "no", None: "not checked (no openssl)"}[group]
    print(f"COVER_CHECK_OK: {cover} TLS 1.3, h2, X25519 {group_note}")
    if args.plain_only:
        print("REALITY round-trip skipped: run without --plain-only on the exit node")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
