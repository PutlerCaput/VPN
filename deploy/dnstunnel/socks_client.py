"""SOCKS5-over-DNS client: a full-duplex proxy through the DNS tunnel.

Runs a local SOCKS5 listener (127.0.0.1:1080). Each incoming CONNECT gets its
own stream id, so several TCP flows multiplex over one UDP socket. Full duplex
is achieved by polling: the download side sends empty chunks, which the server
turns into ``recv`` on the upstream socket and answers with TXT records.

Usage:
    python -m deploy.dnstunnel.socks_client --domain tun.cyberdefency.com \
        --dns 1.1.1.1 --socks-port 1080
"""

from __future__ import annotations

import argparse
import itertools
import socket
import struct
import threading

from deploy.dnstunnel.dnstunnel import (
    build_query,
    connect_header,
    encode_chunk,
    parse_txt_reply,
)

POLL_INTERVAL = 0.25
CHUNK = 120


class DnsStream:
    """One multiplexed byte stream inside the shared UDP socket."""

    def __init__(
        self, sock: socket.socket, domain: str, dns_server: str, stream_id: str
    ):
        self.sock = sock
        self.domain = domain
        self.dns_server = dns_server
        self.stream_id = stream_id
        self._qid = itertools.count(0x1000)
        self._lock = threading.Lock()

    def _roundtrip(self, chunk: bytes) -> bytes:
        name = f"{self.stream_id}.{encode_chunk(chunk)}.{self.domain}"
        qid = next(self._qid) & 0xFFFF
        with self._lock:
            self.sock.sendto(build_query(name, qid, qtype=16), (self.dns_server, 53))
            reply, _peer = self.sock.recvfrom(4096)
        return parse_txt_reply(reply)

    def connect(self, host: str, port: int) -> None:
        self._roundtrip(connect_header(host, port))

    def send(self, data: bytes) -> bytes:
        out = b""
        for chunk in [data[i : i + CHUNK] for i in range(0, len(data), CHUNK)] or [b""]:
            out += self._roundtrip(chunk)
        return out

    def poll(self) -> bytes:
        return self._roundtrip(b"")


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise ConnectionError("connection closed during handshake")
        data += chunk
    return data


def parse_socks5_connect(conn: socket.socket) -> tuple[str, int]:
    """Perform the SOCKS5 greeting + CONNECT exchange, return (host, port)."""
    ver, nmethods = conn.recv(2)
    if ver != 5:
        raise ValueError("not SOCKS5")
    _methods = _recv_exact(conn, nmethods)
    conn.sendall(b"\x05\x00")  # no authentication
    ver, cmd, _rsv, atyp = _recv_exact(conn, 4)
    if ver != 5 or cmd != 1:
        raise ValueError("unsupported command")
    if atyp == 1:  # IPv4
        host = socket.inet_ntoa(_recv_exact(conn, 4))
    elif atyp == 3:  # domain
        length = _recv_exact(conn, 1)[0]
        host = _recv_exact(conn, length).decode("ascii")
    else:
        raise ValueError("unsupported address type")
    port = struct.unpack(">H", _recv_exact(conn, 2))[0]
    return host, port


def handle_connection(
    conn: socket.socket,
    sock: socket.socket,
    domain: str,
    dns_server: str,
    stream_id: str,
) -> None:
    try:
        host, port = parse_socks5_connect(conn)
    except (ValueError, ConnectionError, OSError):
        conn.close()
        return
    try:
        stream = DnsStream(sock, domain, dns_server, stream_id)
        stream.connect(host, port)
    except (OSError, ValueError):
        conn.close()
        return
    conn.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")  # success

    def upload() -> None:
        try:
            while True:
                data = conn.recv(4096)
                if not data:
                    break
                stream.send(data)
        except OSError:
            pass

    def download() -> None:
        try:
            while True:
                data = stream.poll()
                if data:
                    conn.sendall(data)
                else:
                    threading.Event().wait(POLL_INTERVAL)
        except OSError:
            pass

    up = threading.Thread(target=upload, daemon=True)
    down = threading.Thread(target=download, daemon=True)
    up.start()
    down.start()
    up.join()
    conn.close()


def serve(socks_port: int, domain: str, dns_server: str) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(10)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", socks_port))
    listener.listen(64)
    stream_ids = itertools.count(1)
    while True:
        conn, _addr = listener.accept()
        threading.Thread(
            target=handle_connection,
            args=(conn, sock, domain, dns_server, f"{next(stream_ids):02x}"),
            daemon=True,
        ).start()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--dns", default="1.1.1.1")
    parser.add_argument("--socks-port", type=int, default=1080)
    args = parser.parse_args()
    serve(args.socks_port, args.domain, args.dns)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
