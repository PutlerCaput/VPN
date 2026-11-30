"""Render the layered XHTTP/REALITY bundle; never contacts or edits servers.

Layer 0 (primary): NL-1 serves VLESS + REALITY + XHTTP on TCP 443 with no
flow, plus VLESS + REALITY + Vision on TCP 8443 for iOS clients, where
XHTTP + REALITY does not work. Layer 1 (mobile reserve): NL-2 terminates
VLESS + REALITY + Vision on TCP 443 under a Russian cover name, and RU-2
forwards raw TCP to it, so a filter sees a Russian address and a Russian
SNI. RU-1 forwards raw TCP to NL-1 on 443 and 8443. RU never decrypts.

All inventory, keys, UUIDs and client links must stay outside the public
Git repository. Nothing here is installed or validated against real VPS.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess  # nosec B404
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

XRAY_IMAGE = (
    "ghcr.io/xtls/xray-core:26.11.9@"
    "sha256:d42420dca2014cbd06e24daad8a039b455b7d9e905cda1cf871254cfffda2149"
)
HAPROXY_IMAGE = (
    "haproxy:3.2-alpine@"
    "sha256:7816a9801a6846b912bc37e48529808e2fa87c3c47992441940f68e393ebcfeb"
)
DEFAULT_COVER_MAIN = "www.microsoft.com"
DEFAULT_COVER_RU = "www.gosuslugi.ru"
REQUIRED = ("ru1", "ru2", "nl1", "nl2")
REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = Path(__file__).resolve().parent / "templates"

HOSTNAME = re.compile(r"^(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")
PLACEHOLDER = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
KEY = re.compile(r"^[A-Za-z0-9_-]{43}$")


@dataclass(frozen=True)
class Credentials:
    private: str
    public: str
    short_id: str
    user_id: str


@dataclass(frozen=True)
class Inventory:
    ru1: str
    ru2: str
    nl1: str
    nl2: str
    cover_main: str
    cover_ru: str


def _address(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid inventory field: {field}")
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"{field} must be a public IPv4 address") from exc
    if not address.is_global:
        raise ValueError(f"{field} must not be a private/reserved/test IP")
    return str(address)


def _cover(value: object, field: str, default: str) -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a host name")
    name = value.strip().lower()
    if not HOSTNAME.fullmatch(name):
        raise ValueError(f"{field} must be a valid DNS host name")
    return name


def load_inventory(path: Path) -> Inventory:
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Inventory must be a JSON object")
    data: dict[str, Any] = dict(raw)
    inv = Inventory(
        ru1=_address(data.get("ru1"), "ru1"),
        ru2=_address(data.get("ru2"), "ru2"),
        nl1=_address(data.get("nl1"), "nl1"),
        nl2=_address(data.get("nl2"), "nl2"),
        cover_main=_cover(data.get("cover_main"), "cover_main", DEFAULT_COVER_MAIN),
        cover_ru=_cover(data.get("cover_ru"), "cover_ru", DEFAULT_COVER_RU),
    )
    addresses = {inv.ru1, inv.ru2, inv.nl1, inv.nl2}
    if len(addresses) != 4:
        raise ValueError("All four server addresses must be distinct")
    if inv.cover_main == inv.cover_ru:
        raise ValueError("cover_main and cover_ru must differ")
    return inv


def x25519(xray: str) -> tuple[str, str]:
    """Ask the official Xray binary for one key pair; never log the output."""
    completed = subprocess.run(  # noqa: S603  # nosec B603
        [xray, "x25519"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    output = completed.stdout
    private = re.search(r"(?mi)^Private(?:Key| key):\s*(\S+)\s*$", output)
    public = re.search(
        r"(?mi)^(?:Password(?: \(PublicKey\))?|Public(?:Key| key)):\s*(\S+)\s*$",
        output,
    )
    if private is None or public is None:
        raise ValueError("Unexpected output from xray x25519")
    keypair = (private.group(1), public.group(1))
    for value in keypair:
        if not KEY.fullmatch(value):
            raise ValueError("Invalid X25519 key encoding from Xray")
    return keypair


def fresh_credentials(xray: str) -> Credentials:
    private, public = x25519(xray)
    return Credentials(
        private=private,
        public=public,
        short_id=secrets.token_hex(8),
        user_id=str(uuid.uuid4()),
    )


def render_template(name: str, values: dict[str, str]) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    leftover = PLACEHOLDER.search(text)
    if leftover is not None:
        raise ValueError(f"{name}: unfilled placeholder {leftover.group(0)}")
    return text


def xhttp_link(
    host: str,
    port: int,
    cover: str,
    path: str,
    creds: Credentials,
    title: str,
) -> str:
    params = {
        "encryption": "none",
        "security": "reality",
        "sni": cover,
        "fp": "firefox",
        "pbk": creds.public,
        "sid": creds.short_id,
        "spx": "/",
        "type": "xhttp",
        "mode": "auto",
        "host": cover,
        "path": path,
    }
    return f"vless://{creds.user_id}@{host}:{port}?{urlencode(params)}#{quote(title)}"


def raw_link(host: str, port: int, cover: str, creds: Credentials, title: str) -> str:
    params = {
        "encryption": "none",
        "security": "reality",
        "sni": cover,
        "fp": "firefox",
        "pbk": creds.public,
        "sid": creds.short_id,
        "spx": "/",
        "type": "tcp",
        "flow": "xtls-rprx-vision",
    }
    return f"vless://{creds.user_id}@{host}:{port}?{urlencode(params)}#{quote(title)}"


def xray_compose() -> str:
    return (
        "services:\n"
        "  xray:\n"
        f"    image: {XRAY_IMAGE}\n"
        '    network_mode: "host"\n'
        "    restart: unless-stopped\n"
        '    user: "0:0"\n'
        "    read_only: true\n"
        "    cap_drop: [ALL]\n"
        "    cap_add: [NET_BIND_SERVICE]\n"
        "    security_opt: [no-new-privileges:true]\n"
        "    volumes:\n"
        "      - ./config.json:/etc/xray/config.json:ro\n"
        "    command: [run, -c, /etc/xray/config.json]\n"
    )


def haproxy_compose() -> str:
    return (
        "services:\n"
        "  haproxy:\n"
        f"    image: {HAPROXY_IMAGE}\n"
        '    network_mode: "host"\n'
        "    restart: unless-stopped\n"
        '    user: "0:0"\n'
        "    read_only: true\n"
        "    cap_drop: [ALL]\n"
        "    cap_add: [NET_BIND_SERVICE]\n"
        "    security_opt: [no-new-privileges:true]\n"
        "    volumes:\n"
        "      - type: bind\n"
        "        source: ./haproxy.cfg\n"
        "        target: /usr/local/etc/haproxy/haproxy.cfg\n"
        "        read_only: true\n"
        "        bind:\n"
        "          create_host_path: false\n"
    )


def write_private(path: Path, content: str) -> None:
    with path.open("x", encoding="utf-8") as fp:
        fp.write(content)
    path.chmod(0o600)


def config_test(xray: str, path: Path) -> None:
    completed = subprocess.run(  # noqa: S603  # nosec B603
        [xray, "run", "-test", "-c", str(path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode != 0:
        detail = (completed.stdout + completed.stderr).strip().splitlines()
        tail = detail[-1] if detail else "no output"
        raise ValueError(f"Xray rejects {path.name}: {tail}")


def build_links(
    inv: Inventory,
    path: str,
    xhttp: Credentials,
    raw: Credentials,
    ru: Credentials,
) -> list[str]:
    return [
        xhttp_link(inv.nl1, 443, inv.cover_main, path, xhttp, "L0 NL1 xhttp 443"),
        raw_link(inv.nl1, 8443, inv.cover_main, raw, "L0 NL1 raw 8443 ios"),
        xhttp_link(inv.ru1, 443, inv.cover_main, path, xhttp, "L0 RU1 xhttp 443"),
        raw_link(inv.ru1, 8443, inv.cover_main, raw, "L0 RU1 raw 8443 ios"),
        xhttp_link(inv.ru2, 443, inv.cover_ru, path, ru, "L1 RU2 xhttp 443"),
        xhttp_link(inv.nl2, 443, inv.cover_ru, path, ru, "L1 NL2 xhttp 443"),
    ]


def render(
    output: Path,
    inv: Inventory,
    path: str,
    xhttp: Credentials,
    raw: Credentials,
    ru: Credentials,
    xray: str | None,
) -> None:
    destination = output.resolve()
    if destination == REPO_ROOT or REPO_ROOT in destination.parents:
        raise ValueError("Output must be outside the public Git repository")
    if destination.exists():
        raise FileExistsError("Refusing to overwrite existing output directory")

    nl1_config = render_template(
        "nl1-config.json.in",
        {
            "COVER_MAIN": inv.cover_main,
            "PATH_XHTTP": path,
            "UUID_XHTTP": xhttp.user_id,
            "PRIV_XHTTP": xhttp.private,
            "SID_XHTTP": xhttp.short_id,
            "UUID_TCP": raw.user_id,
            "PRIV_TCP": raw.private,
            "SID_TCP": raw.short_id,
        },
    )
    nl2_config = render_template(
        "nl2-config.json.in",
        {
            "COVER_RU": inv.cover_ru,
            "PATH_XHTTP": path,
            "UUID_RU": ru.user_id,
            "PRIV_RU": ru.private,
            "SID_RU": ru.short_id,
        },
    )
    ru1_config = render_template(
        "ru1-haproxy.cfg.in",
        {"NL1_IP": inv.nl1, "COVER_MAIN": inv.cover_main},
    )
    ru2_config = render_template(
        "ru2-haproxy.cfg.in",
        {"NL2_IP": inv.nl2, "COVER_RU": inv.cover_ru},
    )

    old_umask = os.umask(0o077)
    try:
        destination.mkdir(parents=True, mode=0o700)
        try:
            for node, config in (("nl1", nl1_config), ("nl2", nl2_config)):
                folder = destination / node
                folder.mkdir(mode=0o700)
                write_private(folder / "config.json", config)
                if xray is not None:
                    config_test(xray, folder / "config.json")
                write_private(folder / "compose.yaml", xray_compose())

            for node, config in (("ru1", ru1_config), ("ru2", ru2_config)):
                folder = destination / node
                folder.mkdir(mode=0o700)
                write_private(folder / "haproxy.cfg", config)
                write_private(folder / "compose.yaml", haproxy_compose())

            links = build_links(inv, path, xhttp, raw, ru)
            write_private(destination / "vless-links.txt", "\n".join(links) + "\n")
            write_private(
                destination / "README.txt",
                "PRIVATE: never upload this directory to GitHub or a chat.\n"
                "Nothing here is installed or validated against real servers.\n"
                "NL-1: 443 XHTTP+REALITY (no flow) and 8443 raw+REALITY+Vision.\n"
                "NL-2: 443 XHTTP+REALITY under the Russian cover name.\n"
                "RU-1 forwards raw TCP to NL-1:443 and NL-1:8443.\n"
                "RU-2 forwards raw TCP to NL-2:443.\n"
                "RU nodes never decrypt traffic: REALITY ends on NL nodes.\n"
                "Allow NL-2:443 only from RU-2; allow NL-1:443/8443 from RU-1\n"
                "and from client networks that connect directly.\n"
                "Check both cover names from every exit before deployment.\n",
            )
        except Exception:
            shutil.rmtree(destination)
            raise
    finally:
        os.umask(old_umask)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--xray", default="xray", help="trusted Xray CLI on PATH")
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="skip 'xray run -test' on the rendered server configs",
    )
    args = parser.parse_args()
    try:
        inv = load_inventory(args.inventory)
        if args.output.resolve().exists():
            raise FileExistsError("Output directory already exists")
        path = "/" + secrets.token_hex(4)
        # Never print private keys, UUIDs or client links to standard output.
        xhttp = fresh_credentials(args.xray)
        raw = fresh_credentials(args.xray)
        ru = fresh_credentials(args.xray)
        render(
            args.output,
            inv,
            path,
            xhttp,
            raw,
            ru,
            None if args.no_validate else args.xray,
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(f"Created private layered bundle: {args.output}")
    print("Cover names: main and RU; see README.txt for the allowed ports.")
    print("No SSH connections made. Nothing installed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
