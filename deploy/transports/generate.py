"""Render a DPI-resistant transport bundle; never contacts or edits servers.

Each node gets a multi-protocol server config so a client can fall back when one
transport is throttled by TSPU:

  * VLESS + REALITY + Vision on TCP 443 (primary; uTLS fingerprint rotation).
  * Trojan + WebSocket on TCP 8443 (CDN fallback; the CDN fronts the origin).
  * Hysteria2 on UDP 443 (out-of-band UDP fallback via sing-box).

SNI rotation and uTLS fingerprints are emitted as client links so the failover
engine can rotate ``sni``/``fp``/``transport``/``endpoint`` without regenerating
server configs.

All inventory, keys, UUIDs and client links must stay outside the public Git
repository. Nothing here is installed or validated against real VPS.
"""

from __future__ import annotations

import argparse
import base64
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

DEFAULT_SNI_LIST = (
    "www.microsoft.com",
    "www.google.com",
    "www.cloudflare.com",
    "www.apple.com",
    "www.amazon.com",
)
# Covers reachable through Russian mobile "white list" filtering: the TSPU
# lets these domains through, so a REALITY handshake disguised as one of them
# survives the whitelist mode many carriers enable. Keep the list large and
# multi-vertical (gov, banks, marketplaces, media CDN) so the SNI hunter can
# rotate to a currently-alive cover.
WHITELIST_COVERS = (
    "www.gosuslugi.ru",
    "www.sberbank.ru",
    "www.yandex.ru",
    "www.vk.com",
    "www.ozon.ru",
    "www.wildberries.ru",
    "www.mos.ru",
    "cdn-tinkoff.ru",
)
DEFAULT_FINGERPRINTS = ("chrome", "firefox", "safari", "edge", "random")
REALITY_PORT = 443
TROJAN_WS_PORT = 8443
HYSTERIA2_PORT = 443
TROJAN_WS_PATH = "/trojan"
XHTTP_PORT = 8444
TROJAN_XHTTP_PATH = "/xhttp"
LISTEN_ALL = "0.0.0.0"  # nosec B104  # noqa: S104 - server JSON, not a bind
REPO_ROOT = Path(__file__).resolve().parents[2]

# Shadowsocks AEAD ciphers accepted by Outline and every current SS client.
SS_METHODS = (
    "aes-256-gcm",
    "aes-128-gcm",
    "chacha20-ietf-poly1305",
    "2022-blake3-aes-256-gcm",
    "2022-blake3-aes-128-gcm",
)


def ss_link(method: str, password: str, host: str, port: int, name: str = "") -> str:
    """Outline-compatible SIP002 key: ``ss://base64url(method:password)@host:port#name``."""
    if method not in SS_METHODS:
        raise ValueError(f"unsupported shadowsocks method: {method}")
    if not password:
        raise ValueError("shadowsocks password must not be empty")
    if not 1 <= port <= 65535:
        raise ValueError("port must be within 1..65535")
    userinfo = (
        base64.urlsafe_b64encode(f"{method}:{password}".encode()).decode().rstrip("=")
    )
    fragment = f"#{quote(name)}" if name else ""
    return f"ss://{userinfo}@{host}:{port}{fragment}"


HOSTNAME = re.compile(r"^(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")
KEY = re.compile(r"^[A-Za-z0-9_-]{43}$")


@dataclass(frozen=True)
class Credentials:
    private: str
    public: str
    short_id: str
    user_id: str


@dataclass(frozen=True)
class Node:
    name: str
    address: str
    cover: str
    sni_rotation: tuple[str, ...]
    fingerprints: tuple[str, ...]


@dataclass(frozen=True)
class Inventory:
    nodes: tuple[Node, ...]
    trojan_ws_path: str
    hysteria2_port: int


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


def _cover(value: object, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a host name")
    name = value.strip().lower()
    if not HOSTNAME.fullmatch(name):
        raise ValueError(f"{field} must be a valid DNS host name")
    return name


def _cover_list(raw: object, field: str) -> tuple[str, ...]:
    if raw is None:
        return DEFAULT_SNI_LIST
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{field} must be a non-empty list of host names")
    covers = tuple(_cover(item, f"{field}[{idx}]") for idx, item in enumerate(raw))
    if len(set(covers)) != len(covers):
        raise ValueError(f"{field} must not contain duplicates")
    return covers


def _fingerprint_list(raw: object) -> tuple[str, ...]:
    if raw is None:
        return DEFAULT_FINGERPRINTS
    if not isinstance(raw, list) or not raw:
        raise ValueError("fingerprints must be a non-empty list")
    allowed = set(DEFAULT_FINGERPRINTS)
    chosen = tuple(str(item).strip().lower() for item in raw)
    if not set(chosen) <= allowed:
        raise ValueError(f"fingerprints must be a subset of {sorted(allowed)}")
    return chosen


def load_inventory(path: Path) -> Inventory:
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Inventory must be a JSON object")
    data: dict[str, Any] = dict(raw)
    nodes_raw = data.get("nodes")
    if not isinstance(nodes_raw, list) or not nodes_raw:
        raise ValueError("Inventory must contain a non-empty 'nodes' list")
    nodes: list[Node] = []
    seen_names: set[str] = set()
    seen_addresses: set[str] = set()
    whitelist = data.get("whitelist") is True
    for idx, item in enumerate(nodes_raw):
        if not isinstance(item, dict):
            raise ValueError(f"nodes[{idx}] must be an object")
        name = str(item.get("name", "")).strip()
        if not name or not re.fullmatch(r"[a-z0-9_-]{1,32}", name):
            raise ValueError(f"nodes[{idx}].name must be [a-z0-9_-]{{1,32}}")
        if name in seen_names:
            raise ValueError(f"Duplicate node name: {name}")
        seen_names.add(name)
        address = _address(item.get("address"), f"nodes[{idx}].address")
        if address in seen_addresses:
            raise ValueError(f"Duplicate node address: {address}")
        seen_addresses.add(address)
        cover = _cover(item.get("cover"), f"nodes[{idx}].cover")
        if whitelist:
            cover = WHITELIST_COVERS[0]
        rotation = (
            ()
            if whitelist
            else _cover_list(item.get("sni_rotation"), f"nodes[{idx}].sni_rotation")
        )
        nodes.append(
            Node(
                name=name,
                address=address,
                cover=cover,
                sni_rotation=rotation,
                fingerprints=_fingerprint_list(item.get("fingerprints")),
            )
        )
    trojan_path = str(data.get("trojan_ws_path", TROJAN_WS_PATH))
    if not trojan_path.startswith("/") or " " in trojan_path:
        raise ValueError("trojan_ws_path must start with '/' and contain no spaces")
    hysteria2_port = int(data.get("hysteria2_port", HYSTERIA2_PORT))
    if not 1 <= hysteria2_port <= 65535:
        raise ValueError("hysteria2_port must be within 1..65535")
    return Inventory(
        nodes=tuple(nodes), trojan_ws_path=trojan_path, hysteria2_port=hysteria2_port
    )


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


def fresh_credentials(xray: str, *, short_id_len: int = 16) -> Credentials:
    private, public = x25519(xray)
    return Credentials(
        private=private,
        public=public,
        short_id=secrets.token_hex(short_id_len // 2),
        user_id=str(uuid.uuid4()),
    )


def fresh_password() -> str:
    return secrets.token_urlsafe(24)


def xray_config(
    node: Node,
    reality: Credentials,
    trojan_password: str,
    *,
    trojan_path: str,
) -> dict[str, Any]:
    """Xray server config: VLESS+REALITY (443/TCP) + Trojan+WS (8443/TCP)
    + Trojan+XHTTP/SplitHTTP (8444/TCP, CDN fronted)."""
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": "reality-vless",
                "listen": LISTEN_ALL,
                "port": REALITY_PORT,
                "protocol": "vless",
                "settings": {
                    "clients": [{"id": reality.user_id, "flow": "xtls-rprx-vision"}],
                    "decryption": "none",
                },
                "streamSettings": {
                    "network": "raw",
                    "security": "reality",
                    "realitySettings": {
                        "show": False,
                        "target": f"{node.cover}:443",
                        "xver": 0,
                        "serverNames": [node.cover, *node.sni_rotation],
                        "privateKey": reality.private,
                        "shortIds": [reality.short_id],
                    },
                },
                "sniffing": {
                    "enabled": True,
                    "destOverride": ["http", "tls", "quic"],
                    "routeOnly": True,
                },
            },
            {
                "tag": "trojan-ws",
                "listen": LISTEN_ALL,
                "port": TROJAN_WS_PORT,
                "protocol": "trojan",
                "settings": {"clients": [{"password": trojan_password}]},
                "streamSettings": {
                    "network": "ws",
                    "security": "none",
                    "wsSettings": {"path": trojan_path},
                },
            },
            {
                "tag": "trojan-xhttp",
                "listen": LISTEN_ALL,
                "port": XHTTP_PORT,
                "protocol": "trojan",
                "settings": {"clients": [{"password": trojan_password}]},
                "streamSettings": {
                    "network": "xhttp",
                    "security": "none",
                    "xhttpSettings": {"path": TROJAN_XHTTP_PATH},
                },
            },
        ],
        "outbounds": [{"protocol": "freedom", "tag": "direct"}],
    }


def singbox_config(
    node: Node,
    hysteria2_password: str,
    obfs_password: str,
    *,
    hysteria2_port: int,
    cert_path: str = "/opt/transports/tls/cert.pem",
    key_path: str = "/opt/transports/tls/key.pem",
) -> dict[str, Any]:
    """sing-box server config: Hysteria2 (UDP) as the out-of-band fallback."""
    return {
        "log": {"level": "warn"},
        "inbounds": [
            {
                "type": "hysteria2",
                "tag": "hysteria2",
                "listen": "::",
                "listen_port": hysteria2_port,
                "users": [{"password": hysteria2_password}],
                "obfs": {"type": "salamander", "password": obfs_password},
                "tls": {
                    "enabled": True,
                    "server_name": node.cover,
                    "alpn": ["h3"],
                    "certificate_path": cert_path,
                    "key_path": key_path,
                },
            }
        ],
        "outbounds": [{"type": "direct", "tag": "direct"}],
    }


def reality_link(
    node: Node,
    creds: Credentials,
    *,
    fingerprint: str,
    title: str,
) -> str:
    params = {
        "encryption": "none",
        "security": "reality",
        "sni": node.cover,
        "fp": fingerprint,
        "pbk": creds.public,
        "sid": creds.short_id,
        "spx": "/",
        "type": "tcp",
        "flow": "xtls-rprx-vision",
    }
    return f"vless://{creds.user_id}@{node.address}:{REALITY_PORT}?{urlencode(params)}#{quote(title)}"


def trojan_ws_link(
    node: Node,
    password: str,
    *,
    path: str,
    fingerprint: str,
    title: str,
) -> str:
    params = {
        "security": "tls",
        "sni": node.cover,
        "fp": fingerprint,
        "type": "ws",
        "path": path,
        "host": node.cover,
    }
    return f"trojan://{quote(password)}@{node.address}:{TROJAN_WS_PORT}?{urlencode(params)}#{quote(title)}"


def hysteria2_link(
    node: Node,
    password: str,
    obfs_password: str,
    *,
    port: int,
    title: str,
) -> str:
    params = {
        "sni": node.cover,
        "obfs": "salamander",
        "obfs-password": obfs_password,
    }
    return f"hysteria2://{quote(password)}@{node.address}:{port}/?{urlencode(params)}#{quote(title)}"


def trojan_xhttp_link(
    node: Node,
    password: str,
    *,
    path: str,
    title: str,
) -> str:
    """Trojan over XHTTP/SplitHTTP, fronted by the CDN (TLS ends there)."""
    params = {
        "security": "tls",
        "sni": node.cover,
        "fp": "chrome",
        "type": "xhttp",
        "path": path,
        "host": node.cover,
    }
    return f"trojan://{quote(password)}@{node.address}:{XHTTP_PORT}?{urlencode(params)}#{quote(title)}"


def build_links(
    node: Node,
    creds: Credentials,
    trojan_password: str,
    hysteria2_password: str,
    obfs_password: str,
    *,
    trojan_path: str,
    hysteria2_port: int,
) -> list[str]:
    links: list[str] = []
    for fingerprint in node.fingerprints:
        links.append(
            reality_link(
                node, creds, fingerprint=fingerprint, title=f"reality {fingerprint}"
            )
        )
    links.append(
        trojan_ws_link(
            node,
            trojan_password,
            path=trojan_path,
            fingerprint="chrome",
            title="trojan-ws",
        )
    )
    links.append(
        trojan_xhttp_link(
            node,
            trojan_password,
            path=TROJAN_XHTTP_PATH,
            title="trojan-xhttp",
        )
    )
    links.append(
        hysteria2_link(
            node,
            hysteria2_password,
            obfs_password,
            port=hysteria2_port,
            title="hysteria2",
        )
    )
    return links


def _write_private(path: Path, content: str) -> None:
    with path.open("x", encoding="utf-8") as fp:
        fp.write(content)
    path.chmod(0o600)


def _compose() -> str:
    return (
        "services:\n"
        "  xray:\n"
        '    image: "ghcr.io/xtls/xray-core:26.11.9"\n'
        '    network_mode: "host"\n'
        "    restart: unless-stopped\n"
        '    user: "0:0"\n'
        "    read_only: true\n"
        "    cap_drop: [ALL]\n"
        "    cap_add: [NET_BIND_SERVICE]\n"
        "    security_opt: [no-new-privileges:true]\n"
        "    volumes:\n"
        "      - ./xray-config.json:/etc/xray/config.json:ro\n"
        "    command: [run, -c, /etc/xray/config.json]\n"
        "  sing-box:\n"
        '    image: "ghcr.io/sagernet/sing-box:v1.11.0"\n'
        '    network_mode: "host"\n'
        "    restart: unless-stopped\n"
        '    user: "0:0"\n'
        "    read_only: true\n"
        "    cap_drop: [ALL]\n"
        "    cap_add: [NET_BIND_SERVICE]\n"
        "    security_opt: [no-new-privileges:true]\n"
        "    volumes:\n"
        "      - ./singbox-config.json:/etc/sing-box/config.json:ro\n"
        "      - ./tls:/opt/transports/tls:ro\n"
        "    command: [run, -c, /etc/sing-box/config.json]\n"
    )


def render(output: Path, inv: Inventory, creds: dict[str, Credentials]) -> None:
    destination = output.resolve()
    if destination == REPO_ROOT or REPO_ROOT in destination.parents:
        raise ValueError("Output must be outside the public Git repository")
    if destination.exists():
        raise FileExistsError("Refusing to overwrite existing output directory")

    old_umask = os.umask(0o077)
    try:
        destination.mkdir(parents=True, mode=0o700)
        try:
            for node in inv.nodes:
                node_creds = creds[node.name]
                trojan_password = fresh_password()
                hysteria2_password = fresh_password()
                obfs_password = fresh_password()
                folder = destination / node.name
                folder.mkdir(mode=0o700)
                _write_private(
                    folder / "xray-config.json",
                    json.dumps(
                        xray_config(
                            node,
                            node_creds,
                            trojan_password,
                            trojan_path=inv.trojan_ws_path,
                        ),
                        indent=2,
                    )
                    + "\n",
                )
                _write_private(
                    folder / "singbox-config.json",
                    json.dumps(
                        singbox_config(
                            node,
                            hysteria2_password,
                            obfs_password,
                            hysteria2_port=inv.hysteria2_port,
                        ),
                        indent=2,
                    )
                    + "\n",
                )
                _write_private(folder / "compose.yaml", _compose())
                links = build_links(
                    node,
                    node_creds,
                    trojan_password,
                    hysteria2_password,
                    obfs_password,
                    trojan_path=inv.trojan_ws_path,
                    hysteria2_port=inv.hysteria2_port,
                )
                _write_private(
                    folder / "links.txt",
                    "\n".join(links) + "\n",
                )
            _write_private(
                destination / "README.txt",
                "PRIVATE: never upload this directory to GitHub or a chat.\n"
                "Nothing here is installed or validated against real servers.\n"
                "Xray: VLESS+REALITY+Vision on 443/TCP; Trojan+WS on 8443/TCP; "
                "Trojan+XHTTP/SplitHTTP on 8444/TCP (CDN fronted).\n"
                "sing-box: Hysteria2 on 443/UDP (needs a real TLS cert in ./tls).\n"
                "Client links rotate uTLS fingerprints; SNI rotation lists are\n"
                "in the server configs and are meant for the ML failover engine.\n"
                "Open 443/TCP, 8443/TCP and 8444/TCP; open 443/UDP for Hysteria2.\n",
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
    args = parser.parse_args()
    try:
        inv = load_inventory(args.inventory)
        if args.output.resolve().exists():
            raise FileExistsError("Output directory already exists")
        # Never print private keys, UUIDs or client links to standard output.
        creds = {node.name: fresh_credentials(args.xray) for node in inv.nodes}
        render(args.output, inv, creds)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(f"Created private transport bundle: {args.output}")
    print("No SSH connections made. Nothing installed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
