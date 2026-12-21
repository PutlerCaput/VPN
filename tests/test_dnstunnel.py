"""Offline tests for the TCP-over-DNS prototype tunnel."""

from __future__ import annotations

import pytest

from deploy.dnstunnel.dnstunnel import (
    build_query,
    build_txt_reply,
    connect_header,
    decode_chunk,
    encode_chunk,
    parse_connect_header,
    parse_query,
    parse_txt_reply,
    split_chunks,
)


@pytest.mark.parametrize(
    "payload",
    [b"", b"hello", b"\x00\x01\x02\xff", bytes(range(256)), b"GET / HTTP/1.1\r\n" * 4],
)
def test_encode_decode_roundtrip(payload: bytes) -> None:
    assert decode_chunk(encode_chunk(payload)) == payload


def test_encode_chunk_is_label_safe_lowercase() -> None:
    encoded = encode_chunk(b"test")
    assert encoded == encoded.lower()
    assert all(c.isalnum() for c in encoded)


def test_split_chunks_roundtrip() -> None:
    data = bytes(x % 256 for x in range(300))
    assert b"".join(split_chunks(data)) == data
    assert split_chunks(b"") == [b""]
    assert all(len(c) <= 120 for c in split_chunks(data))


def test_query_roundtrip() -> None:
    query = build_query("abc.tun.cyberdefency.com", 0x1234)
    query_id, name, qtype = parse_query(query)
    assert query_id == 0x1234
    assert name == "abc.tun.cyberdefency.com"
    assert qtype == 1


def test_txt_reply_roundtrip() -> None:
    query = build_query("abc.tun.cyberdefency.com")
    reply = build_txt_reply(query, b"upstream bytes")
    assert parse_txt_reply(reply) == b"upstream bytes"


def test_txt_reply_splits_across_multiple_records() -> None:
    query = build_query("abc.tun.cyberdefency.com")
    reply = build_txt_reply(query, b"x" * 500)
    assert parse_txt_reply(reply) == b"x" * 500


def test_txt_reply_large_payload_roundtrip() -> None:
    query = build_query("abc.tun.cyberdefency.com")
    payload = bytes(x % 256 for x in range(1000))
    reply = build_txt_reply(query, payload)
    assert parse_txt_reply(reply) == payload


def test_connect_header_roundtrip() -> None:
    host, port = parse_connect_header(connect_header("example.com", 443))
    assert host == "example.com"
    assert port == 443


def test_parse_connect_header_rejects_garbage() -> None:
    with pytest.raises(ValueError, match="bad CONNECT header"):
        parse_connect_header(b"not a header")
