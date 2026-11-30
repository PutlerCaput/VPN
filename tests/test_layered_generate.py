"""Offline tests for the layered bundle: no SSH, Xray binary or network access."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

from deploy.layered import generate

INV = {
    "ru1": "45.12.34.56",
    "ru2": "45.12.34.57",
    "nl1": "5.61.23.45",
    "nl2": "5.61.23.46",
}
CREDS = generate.Credentials(
    private="A" * 43,
    public="B" * 43,
    short_id="0a1b2c3d4e5f6071",
    user_id="00000000-0000-4000-8000-000000000001",
)


def write_inventory(directory: Path, data: dict[str, str]) -> Path:
    path = directory / "inventory.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_inventory_defaults_and_cover_override(tmp_path: Path) -> None:
    inv = generate.load_inventory(write_inventory(tmp_path, INV))
    assert inv.cover_main == generate.DEFAULT_COVER_MAIN
    assert inv.cover_ru == generate.DEFAULT_COVER_RU
    inv = generate.load_inventory(
        write_inventory(tmp_path, {**INV, "cover_ru": "ya.ru"})
    )
    assert inv.cover_ru == "ya.ru"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"nl1": "10.0.0.1"}, "private/reserved"),
        ({"ru1": "45.12.34.57"}, "distinct"),
        ({"cover_main": "not a name"}, "valid DNS"),
        ({"cover_ru": "  "}, "valid DNS"),
    ],
)
def test_inventory_rejects_bad_values(
    tmp_path: Path, change: dict[str, str], message: str
) -> None:
    data = {**INV, **change}
    with pytest.raises(ValueError, match=message):
        generate.load_inventory(write_inventory(tmp_path, data))


def test_render_template_fills_every_placeholder() -> None:
    text = generate.render_template(
        "ru2-haproxy.cfg.in", {"NL2_IP": "5.61.23.46", "COVER_RU": "ya.ru"}
    )
    assert "{{" not in text
    assert "5.61.23.46:443" in text
    assert "ya.ru" in text
    with pytest.raises(ValueError, match="unfilled placeholder"):
        generate.render_template("ru2-haproxy.cfg.in", {"NL2_IP": "5.61.23.46"})


def test_links_have_expected_transport_and_fingerprint() -> None:
    inv = generate.Inventory(
        ru1=INV["ru1"],
        ru2=INV["ru2"],
        nl1=INV["nl1"],
        nl2=INV["nl2"],
        cover_main="www.microsoft.com",
        cover_ru="ya.ru",
    )
    links = generate.build_links(inv, "/0a1b2c3d", CREDS, CREDS, CREDS)
    assert len(links) == 6
    xhttp, raw, ru_xhttp, ru_raw, ru_cover, nl2_cover = links
    assert "type=xhttp" in xhttp
    assert "flow=" not in xhttp
    assert "fp=firefox" in xhttp
    assert "sni=www.microsoft.com" in xhttp
    assert "mode=auto" in xhttp
    assert "path=%2F0a1b2c3d" in xhttp
    assert "type=tcp" in raw
    assert "flow=xtls-rprx-vision" in raw
    assert f"@{inv.nl1}:8443" in raw
    assert f"@{inv.ru1}:443" in ru_xhttp
    assert "type=xhttp" in ru_xhttp
    assert f"@{inv.ru1}:8443" in ru_raw
    assert f"@{inv.ru2}:443" in ru_cover
    assert "type=xhttp" in ru_cover
    assert "flow=" not in ru_cover
    assert "sni=ya.ru" in ru_cover
    assert f"@{inv.nl2}:443" in nl2_cover
    assert "type=xhttp" in nl2_cover
    assert "flow=" not in nl2_cover
    assert "sni=ya.ru" in nl2_cover


def test_render_writes_private_bundle(tmp_path: Path) -> None:
    inv = generate.Inventory(
        ru1=INV["ru1"],
        ru2=INV["ru2"],
        nl1=INV["nl1"],
        nl2=INV["nl2"],
        cover_main="www.microsoft.com",
        cover_ru="ya.ru",
    )
    output = tmp_path / "bundle"
    generate.render(output, inv, "/0a1b2c3d", CREDS, CREDS, CREDS, None)

    nl1 = json.loads((output / "nl1" / "config.json").read_text())
    ports = [inbound["port"] for inbound in nl1["inbounds"]]
    assert ports == [443, 8443]
    xhttp, raw = nl1["inbounds"]
    assert xhttp["streamSettings"]["network"] == "xhttp"
    assert xhttp["settings"]["clients"][0]["flow"] == ""
    assert raw["streamSettings"]["network"] == "raw"
    assert raw["settings"]["clients"][0]["flow"] == "xtls-rprx-vision"

    nl2 = json.loads((output / "nl2" / "config.json").read_text())
    assert nl2["inbounds"][0]["port"] == 443
    settings = nl2["inbounds"][0]["streamSettings"]["realitySettings"]
    assert settings["serverNames"] == ["ya.ru"]

    for node in ("nl1", "nl2", "ru1", "ru2"):
        assert (output / node / "compose.yaml").is_file()
    assert (output / "vless-links.txt").is_file()
    assert (output / "README.txt").is_file()

    # Windows does not map POSIX modes: chmod only toggles the read-only flag there.
    if sys.platform != "win32":
        mode = stat.S_IMODE((output / "nl1" / "config.json").stat().st_mode)
        assert mode == 0o600
        assert stat.S_IMODE(output.stat().st_mode) == 0o700


def test_render_refuses_output_inside_repository(tmp_path: Path) -> None:
    inv = generate.Inventory(
        ru1=INV["ru1"],
        ru2=INV["ru2"],
        nl1=INV["nl1"],
        nl2=INV["nl2"],
        cover_main="www.microsoft.com",
        cover_ru="ya.ru",
    )
    target = generate.REPO_ROOT / "deploy" / "layered" / "must-not-exist"
    with pytest.raises(ValueError, match="outside the public Git repository"):
        generate.render(target, inv, "/0a1b2c3d", CREDS, CREDS, CREDS, None)
    assert not target.exists()


def test_render_never_overwrites_existing_output(tmp_path: Path) -> None:
    inv = generate.Inventory(
        ru1=INV["ru1"],
        ru2=INV["ru2"],
        nl1=INV["nl1"],
        nl2=INV["nl2"],
        cover_main="www.microsoft.com",
        cover_ru="ya.ru",
    )
    output = tmp_path / "bundle"
    output.mkdir()
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        generate.render(output, inv, "/0a1b2c3d", CREDS, CREDS, CREDS, None)
