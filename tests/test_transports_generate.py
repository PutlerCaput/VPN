"""Offline tests for the transport bundle: no SSH, Xray binary or network access."""

from __future__ import annotations

import base64
import json
import stat
import sys
from pathlib import Path

import pytest

from deploy.transports import generate

INV = {
    "nodes": [
        {"name": "nl1", "address": "5.61.23.45", "cover": "www.microsoft.com"},
        {"name": "nl2", "address": "5.61.23.46", "cover": "ya.ru"},
    ]
}

CREDS = {
    "nl1": generate.Credentials(
        private="A" * 43,
        public="B" * 43,
        short_id="0a1b2c3d4e5f6071",
        user_id="00000000-0000-4000-8000-000000000001",
    ),
    "nl2": generate.Credentials(
        private="C" * 43,
        public="D" * 43,
        short_id="1020304050607080",
        user_id="00000000-0000-4000-8000-000000000002",
    ),
}

TROJAN_PW = "trojan-secret"
HY2_PW = "hy2-secret"
OBFS_PW = "obfs-secret"


def write_inventory(directory: Path, data: dict[str, object]) -> Path:
    path = directory / "inventory.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_inventory_defaults_and_overrides(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    assert len(inv.nodes) == 2
    assert inv.nodes[0].cover == "www.microsoft.com"
    assert inv.nodes[0].sni_rotation == generate.DEFAULT_SNI_LIST
    assert inv.nodes[0].fingerprints == generate.DEFAULT_FINGERPRINTS
    assert inv.trojan_ws_path == generate.TROJAN_WS_PATH
    assert inv.hysteria2_port == generate.HYSTERIA2_PORT

    inv = generate.load_inventory(
        write_inventory(
            tmp_path,
            {
                "nodes": [
                    {
                        "name": "nl1",
                        "address": "5.61.23.45",
                        "cover": "www.microsoft.com",
                        "sni_rotation": ["www.google.com"],
                        "fingerprints": ["chrome"],
                    }
                ],
                "trojan_ws_path": "/custom",
                "hysteria2_port": 8443,
            },
        )
    )
    assert inv.nodes[0].sni_rotation == ("www.google.com",)
    assert inv.nodes[0].fingerprints == ("chrome",)
    assert inv.trojan_ws_path == "/custom"
    assert inv.hysteria2_port == 8443


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"nodes": []}, "non-empty 'nodes'"),
        (
            {
                "nodes": [
                    {"name": "nl1", "address": "10.0.0.1", "cover": "www.microsoft.com"}
                ]
            },
            "private/reserved",
        ),
        (
            {
                "nodes": [
                    {"name": "nl1", "address": "5.61.23.45", "cover": "not a name"}
                ]
            },
            "valid DNS",
        ),
        (
            {
                "nodes": [
                    {
                        "name": "nl1",
                        "address": "5.61.23.45",
                        "cover": "www.microsoft.com",
                    },
                    {"name": "nl1", "address": "5.61.23.46", "cover": "ya.ru"},
                ]
            },
            "Duplicate node name",
        ),
        (
            {
                "nodes": [
                    {
                        "name": "nl1",
                        "address": "5.61.23.45",
                        "cover": "www.microsoft.com",
                    },
                    {"name": "nl2", "address": "5.61.23.45", "cover": "ya.ru"},
                ]
            },
            "Duplicate node address",
        ),
        ({"trojan_ws_path": "trojan"}, "must start with"),
        ({"hysteria2_port": 0}, "within 1..65535"),
    ],
)
def test_inventory_rejects_bad_values(
    tmp_path: Path, change: dict[str, object], message: str
) -> None:
    data = {**INV, **change}
    with pytest.raises(ValueError, match=message):
        generate.load_inventory(write_inventory(tmp_path, data))


def test_inventory_rejects_unknown_fingerprint(tmp_path: Path) -> None:
    data = {
        "nodes": [
            {
                "name": "nl1",
                "address": "5.61.23.45",
                "cover": "www.microsoft.com",
                "fingerprints": ["netscape"],
            }
        ]
    }
    with pytest.raises(ValueError, match="subset of"):
        generate.load_inventory(write_inventory(tmp_path, data))


def test_xray_config_ports_reality_rotation_and_ws_path(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    node = inv.nodes[0]
    config = generate.xray_config(node, CREDS["nl1"], "secret", trojan_path="/trojan")
    ports = [inbound["port"] for inbound in config["inbounds"]]
    assert ports == [
        generate.REALITY_PORT,
        generate.TROJAN_WS_PORT,
        generate.XHTTP_PORT,
    ]
    reality, trojan, xhttp = config["inbounds"]
    assert reality["protocol"] == "vless"
    assert reality["settings"]["clients"][0]["flow"] == "xtls-rprx-vision"
    settings = reality["streamSettings"]["realitySettings"]
    assert settings["serverNames"] == [node.cover, *node.sni_rotation]
    assert settings["privateKey"] == CREDS["nl1"].private
    assert settings["shortIds"] == [CREDS["nl1"].short_id]
    assert trojan["protocol"] == "trojan"
    assert trojan["streamSettings"]["network"] == "ws"
    assert trojan["streamSettings"]["wsSettings"]["path"] == "/trojan"
    assert xhttp["protocol"] == "trojan"
    assert xhttp["streamSettings"]["network"] == "xhttp"
    assert xhttp["streamSettings"]["xhttpSettings"]["path"] == "/xhttp"


def test_singbox_config_hysteria2_with_obfs(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    node = inv.nodes[0]
    config = generate.singbox_config(
        node, "hy2-secret", "obfs-secret", hysteria2_port=443
    )
    inbound = config["inbounds"][0]
    assert inbound["type"] == "hysteria2"
    assert inbound["listen_port"] == 443
    assert inbound["users"] == [{"password": HY2_PW}]
    assert inbound["obfs"] == {"type": "salamander", "password": OBFS_PW}
    assert inbound["tls"]["enabled"] is True


def test_build_links_rotates_fingerprints_and_adds_fallbacks(
    tmp_path: Path,
) -> None:
    inv = generate.load_inventory(
        write_inventory(
            tmp_path,
            {
                "nodes": [
                    {
                        "name": "nl1",
                        "address": "5.61.23.45",
                        "cover": "www.microsoft.com",
                        "fingerprints": ["chrome", "firefox"],
                    }
                ]
            },
        )
    )
    node = inv.nodes[0]
    links = generate.build_links(
        node,
        CREDS["nl1"],
        TROJAN_PW,
        HY2_PW,
        OBFS_PW,
        trojan_path="/trojan",
        hysteria2_port=443,
    )
    assert len(links) == 5
    assert links[0].startswith("vless://")
    assert "fp=chrome" in links[0]
    assert "flow=xtls-rprx-vision" in links[0]
    assert "sni=www.microsoft.com" in links[0]
    assert "type=tcp" in links[0]
    assert links[1].startswith("vless://")
    assert "fp=firefox" in links[1]
    assert links[2].startswith("trojan://")
    assert "type=ws" in links[2]
    assert "path=%2Ftrojan" in links[2]
    assert links[3].startswith("trojan://")
    assert "type=xhttp" in links[3]
    assert "path=%2Fxhttp" in links[3]
    assert "host=www.microsoft.com" in links[3]
    assert links[4].startswith("hysteria2://")
    assert "obfs=salamander" in links[4]


def test_render_writes_private_bundle(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    output = tmp_path / "bundle"
    generate.render(output, inv, CREDS)

    for node in inv.nodes:
        xray = json.loads((output / node.name / "xray-config.json").read_text())
        assert xray["inbounds"][0]["port"] == generate.REALITY_PORT
        assert (output / node.name / "singbox-config.json").is_file()
        assert (output / node.name / "compose.yaml").is_file()
        assert (output / node.name / "links.txt").is_file()
    assert (output / "README.txt").is_file()

    if sys.platform != "win32":
        mode = stat.S_IMODE((output / "nl1" / "xray-config.json").stat().st_mode)
        assert mode == 0o600
        assert stat.S_IMODE(output.stat().st_mode) == 0o700


def test_render_refuses_output_inside_repository(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    target = generate.REPO_ROOT / "deploy" / "transports" / "must-not-exist"
    with pytest.raises(ValueError, match="outside the public Git repository"):
        generate.render(target, inv, CREDS)
    assert not target.exists()


def test_render_never_overwrites_existing_output(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    output = tmp_path / "bundle"
    output.mkdir()
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        generate.render(output, inv, CREDS)


def test_inventory_whitelist_mode_uses_whitelist_cover(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, {**INV, "whitelist": True}))
    for node in inv.nodes:
        assert node.cover == generate.WHITELIST_COVERS[0]
        assert node.sni_rotation == ()


def test_ss_link_is_outline_compatible() -> None:
    link = generate.ss_link("aes-256-gcm", "secret", "1.2.3.4", 8388, "RU-1")
    assert link.startswith("ss://")
    userinfo, _, rest = link[5:].partition("@")
    padded = userinfo + "=" * (-len(userinfo) % 4)
    assert base64.urlsafe_b64decode(padded).decode() == "aes-256-gcm:secret"
    assert rest == "1.2.3.4:8388#RU-1"


def test_ss_link_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        generate.ss_link("rc4-md5", "x", "1.2.3.4", 8388)
    with pytest.raises(ValueError, match="password"):
        generate.ss_link("aes-256-gcm", "", "1.2.3.4", 8388)
