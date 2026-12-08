"""Extra entry addresses: the host table logic and the panel calls."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from services.hiddify import HiddifyClient

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "vpn_entries", ROOT / "scripts" / "vpn_entries.py"
)
assert spec is not None
assert spec.loader is not None
entries = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entries)

TAG = "VLESS TCP REALITY"
HOSTS: dict[str, Any] = {
    TAG: [
        {
            "remark": "CHEBURNET",
            "address": "198.51.100.65",
            "port": 443,
            "sni": "www.apple.com",
            "host": "",
            "security": "inbound_default",
            "fingerprint": "chrome",
            "is_disabled": False,
        }
    ],
    "Shadowsocks TCP": [{"remark": "x", "address": "{SERVER_IP}", "port": None}],
}


def test_adding_copies_the_settings_and_changes_only_the_address() -> None:
    result = entries.with_added(HOSTS, TAG, "198.51.100.172", 2096)
    assert len(result[TAG]) == 2
    first, new = result[TAG]
    assert first == HOSTS[TAG][0]
    assert (new["address"], new["port"]) == ("198.51.100.172", 2096)
    assert new["sni"] == "www.apple.com"
    assert new["fingerprint"] == "chrome"
    assert new["remark"] == "CHEBURNET (198.51.100.172)"
    assert result["Shadowsocks TCP"] == HOSTS["Shadowsocks TCP"]
    # The input is not touched, and adding twice changes nothing.
    assert len(HOSTS[TAG]) == 1
    assert entries.with_added(result, TAG, "198.51.100.172", 2096) == result


def test_removing_keeps_at_least_one_address() -> None:
    added = entries.with_added(HOSTS, TAG, "198.51.100.172", 2096)
    back = entries.without(added, TAG, "198.51.100.172", 2096)
    assert back == HOSTS
    with pytest.raises(ValueError, match=r"last address"):
        entries.without(HOSTS, TAG, "198.51.100.65", 443)


@pytest.mark.parametrize(
    "value", ["198.51.100.172", "198.51.100.172:0", "x:443", "a b:1", "1.2.3.4:70000"]
)
def test_bad_targets_are_refused(value: str) -> None:
    with pytest.raises(ValueError, match=r"expected ADDRESS:PORT|not an IP"):
        entries.parse_target(value)


def test_targets() -> None:
    assert entries.parse_target("198.51.100.172:2096") == ("198.51.100.172", 2096)
    assert entries.parse_target("de.example.com:443") == ("de.example.com", 443)


def test_the_description_prints_addresses_and_covers_only() -> None:
    text = "\n".join(entries.describe(HOSTS))
    assert "VLESS TCP REALITY: 198.51.100.65:443 cover=www.apple.com" in text
    assert "Shadowsocks TCP: {SERVER_IP}:inbound port" in text


def test_hiddify_client_has_no_host_table_api() -> None:
    assert not hasattr(HiddifyClient, "get_hosts")
    assert not hasattr(HiddifyClient, "put_hosts")


def test_the_panels_default_address_can_be_dropped() -> None:
    hosts = {
        "VLESS-TCP-REALITY-RU": [
            {"address": "{SERVER_IP}", "port": None, "sni": ""},
            {"address": "198.51.100.7", "port": 2083, "sni": ""},
        ]
    }
    result = entries.without(hosts, "VLESS-TCP-REALITY-RU", "{SERVER_IP}", 0)
    assert result["VLESS-TCP-REALITY-RU"] == [
        {"address": "198.51.100.7", "port": 2083, "sni": ""}
    ]
    only_default = {"X": [{"address": "{SERVER_IP}", "port": None}]}
    with pytest.raises(ValueError, match=r"last address"):
        entries.without(only_default, "X", "{SERVER_IP}", 0)


def test_the_fingerprint_goes_on_every_address() -> None:
    result = entries.with_fingerprint(HOSTS, "chrome")
    assert {e["fingerprint"] for tag in result.values() for e in tag} == {"chrome"}
    assert "fingerprint" not in HOSTS["Shadowsocks TCP"][0]  # input untouched
    with pytest.raises(ValueError, match=r"fingerprint is one of"):
        entries.with_fingerprint(HOSTS, "netscape")
    assert "fingerprint=chrome" in "\n".join(entries.describe(HOSTS))


def test_a_fragmented_copy_sits_next_to_the_plain_address() -> None:
    added = entries.with_fragment_copy(
        HOSTS, "198.51.100.65", 443, "100-200,10-20,tlshello"
    )
    plain, copy_ = added[TAG]
    assert plain == HOSTS[TAG][0]
    assert copy_["fragment_setting"] == "100-200,10-20,tlshello"
    assert copy_["remark"] == "CHEBURNET (fragment)"
    assert (copy_["address"], copy_["port"], copy_["sni"]) == (
        "198.51.100.65",
        443,
        "www.apple.com",
    )
    assert "fragment=100-200,10-20,tlshello" in "\n".join(entries.describe(added))
    # Twice is once; taking it away leaves the plain one.
    assert (
        entries.with_fragment_copy(
            added, "198.51.100.65", 443, "100-200,10-20,tlshello"
        )
        == added
    )
    assert entries.without_fragment_copy(added, "198.51.100.65", 443) == HOSTS
    with pytest.raises(ValueError, match=r"fragment setting"):
        entries.with_fragment_copy(HOSTS, "198.51.100.65", 443, "lots")
    with pytest.raises(ValueError, match=r"no plain address"):
        entries.with_fragment_copy(HOSTS, "203.0.113.9", 443, "100-200,10-20,tlshello")
