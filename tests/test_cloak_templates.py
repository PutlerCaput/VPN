"""Offline checks for the Cloak transport templates (no cloak binary or network)."""

from __future__ import annotations

import json
from pathlib import Path

CLOAK_DIR = Path(__file__).resolve().parents[1] / "deploy" / "cloak"


def test_server_config_is_valid_json_with_required_fields() -> None:
    config = json.loads((CLOAK_DIR / "server-config.json").read_text(encoding="utf-8"))
    assert config["ProxyBook"]["shadowsocks"] == "127.0.0.1:8388"
    assert config["BindAddr"] == [":443"]
    assert config["ServerName"]
    assert config["RedirectURL"].startswith("https://")
    assert config["TLSCert"].startswith("/")


def test_client_template_contains_placeholders_not_secrets() -> None:
    config = json.loads(
        (CLOAK_DIR / "client-template.json").read_text(encoding="utf-8")
    )
    assert "<CLOAK_UID" in config["UID"]
    assert "<CLOAK_SERVER_PUBLIC_KEY" in config["PublicKey"]
    assert "<SERVER_IP>" in config["ServerAddr"]
    assert config["BrowserSig"] in {"chrome", "firefox", "safari", "edge"}
    assert config["ProxyBook"]["shadowsocks"] == "127.0.0.1:8388"


def test_compose_runs_cloak_and_shadowsocks_on_host_network() -> None:
    text = (CLOAK_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "cbeuw/cloak" in text
    assert "shadowsocks" in text
    assert "network_mode" in text
