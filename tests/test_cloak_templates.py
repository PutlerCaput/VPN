"""Offline checks for the Cloak transport templates (no ck-server binary or network)."""

from __future__ import annotations

import json
from pathlib import Path

CLOAK_DIR = Path(__file__).resolve().parents[1] / "deploy" / "cloak"


def _load(name: str) -> dict[str, object]:
    return json.loads((CLOAK_DIR / name).read_text(encoding="utf-8"))


def test_server_config_uses_ck_server_fields() -> None:
    config = _load("server-config.json")
    assert config["ProxyBook"] == {"shadowsocks": ["tcp", "127.0.0.1:8388"]}
    assert config["BindAddr"] == [":443"]
    assert config["RedirAddr"]
    assert "ck-server -key" in str(config["PrivateKey"])
    assert config["BypassUID"]
    assert config["KeepAlive"] == 0


def test_client_template_uses_official_fields() -> None:
    config = _load("client-template.json")
    assert "BypassUID" in str(config["UID"])
    assert config["Transport"] == "direct"
    assert config["ProxyMethod"] == "shadowsocks"
    assert config["EncryptionMethod"] == "plain"
    assert config["BrowserSig"] in {"chrome", "firefox", "safari"}
    assert "ck-server -key" in str(config["PublicKey"])
    assert "<" in str(config["PublicKey"])


def test_compose_runs_ck_server_and_shadowsocks_on_host_network() -> None:
    text = (CLOAK_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "ck-server" in text
    assert "shadowsocks" in text
    assert "network_mode" in text
