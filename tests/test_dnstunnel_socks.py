"""Offline tests for the SOCKS5-over-DNS client."""

from __future__ import annotations

import struct

from deploy.dnstunnel.dnstunnel import build_query, connect_header, encode_chunk
from deploy.dnstunnel.socks_client import DnsStream, parse_socks5_connect


class FakeConn:
    def __init__(self, incoming: bytes):
        self.buf = incoming
        self.sent = b""

    def recv(self, n: int) -> bytes:
        data = self.buf[:n]
        self.buf = self.buf[n:]
        return data

    def sendall(self, data: bytes) -> None:
        self.sent += data

    def close(self) -> None:
        pass


def _connect_request(atyp: bytes, addr: bytes) -> bytes:
    return b"\x05\x01\x00\x03\x00" + atyp + addr + b"\x00\x50"


def test_parse_socks5_connect_domain() -> None:
    request = (
        b"\x05\x01\x00"
        + b"\x05\x01\x00\x03"
        + bytes([11])
        + b"example.com"
        + struct.pack(">H", 443)
    )
    conn = FakeConn(request)
    host, port = parse_socks5_connect(conn)
    assert host == "example.com"
    assert port == 443
    assert conn.sent == b"\x05\x00"


def test_parse_socks5_connect_ipv4() -> None:
    request = (
        b"\x05\x01\x00"
        + b"\x05\x01\x00\x01"
        + bytes([1, 2, 3, 4])
        + struct.pack(">H", 80)
    )
    conn = FakeConn(request)
    host, port = parse_socks5_connect(conn)
    assert host == "1.2.3.4"
    assert port == 80


def test_dns_stream_send_returns_reply() -> None:
    class FakeSock:
        def sendto(self, data, _addr):
            self._qname = _name_from_query(data)

        def recvfrom(self, _n):
            return _txt_reply(b"hello", _encode_name(self._qname)), ("x", 0)

    sock = FakeSock()
    stream = DnsStream(sock, "tun.cyberdefency.com", "1.1.1.1", "00")
    assert stream.send(b"hello") == b"hello"


def test_connect_header_and_query_helpers() -> None:
    assert connect_header("example.com", 443) == b"C example.com 443"
    assert encode_chunk(b"x").isalnum()
    assert build_query("a.b", 0x1234, 16)[0:2] == b"\x12\x34"


def _name_from_query(q: bytes) -> str:
    offset = 12
    labels = []
    while q[offset] != 0:
        ln = q[offset]
        labels.append(q[offset + 1 : offset + 1 + ln].decode("ascii"))
        offset += 1 + ln
    return ".".join(labels)


def _encode_name(name: str) -> bytes:
    out = bytearray()
    for part in name.split("."):
        raw = part.encode("ascii")
        out.append(len(raw))
        out += raw
    out.append(0)
    return bytes(out)


def _txt_reply(payload: bytes, qname: bytes) -> bytes:
    rdata_len = 1 + len(payload)
    header = b"\x12\x34\x85\x80\x00\x01\x00\x01\x00\x00\x00\x00"
    question = qname + b"\x00\x10\x00\x01"
    answer = (
        b"\xc0\x0c"
        + b"\x00\x10\x00\x01"
        + b"\x00\x00\x00\x3c"
        + struct.pack(">H", rdata_len)
        + bytes([len(payload)])
        + payload
    )
    return header + question + answer
