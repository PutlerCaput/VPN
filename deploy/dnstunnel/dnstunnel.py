"""TCP-over-DNS prototype tunnel (authoritative-subdomain mode).

When TCP and UDP to the VPN server are both blocked but plain DNS still
resolves, this tool tunnels traffic inside DNS queries to a subdomain
delegated to our server (NS delegation on the DNS provider, e.g.
``tun.cyberdefency.com NS <server-ip>``).

Wire format (keep-alive friendly, survives recursive resolvers):

  client -> server: A query  <base32(chunk)>.<domain>
  server -> client: TXT answer with up to 220 bytes of upstream data

Chunk 0 carries ``C <host> <port>`` (ASCII) to open the upstream TCP socket.
Each query carries the next payload chunk; the TXT answer carries upstream
bytes read after the previous exchange. Chunks are <= 120 bytes so the base32
label stays below the 253-byte name limit.

This is a PROOF-OF-CONCEPT relay: single client, half-duplex ping-pong. A
production version would multiplex streams and reorder chunks.
"""

from __future__ import annotations

import argparse
import base64
import socket
import struct

CHUNK = 120
MAX_TXT = 1000
PROTO_HEADER = 12

b32encode = base64.b32encode
b32decode = base64.b32decode


def encode_chunk(data: bytes) -> str:
    """Payload -> label-safe lowercase base32 (no padding)."""
    return b32encode(data).decode("ascii").lower().rstrip("=")


def decode_chunk(text: str) -> bytes:
    """Label-safe base32 -> payload (padding restored)."""
    pad = (-len(text)) % 8
    return b32decode((text.upper() + "=" * pad).encode("ascii"))


def split_chunks(data: bytes, size: int = CHUNK) -> list[bytes]:
    """Split a byte string into DNS-sized chunks."""
    if not data:
        return [b""]
    return [data[i : i + size] for i in range(0, len(data), size)]


def encode_labels(host: str) -> bytes:
    """Hostname -> wire-format DNS labels."""
    out = bytearray()
    for part in host.split("."):
        raw = part.encode("ascii")
        out.append(len(raw))
        out += raw
    out.append(0)
    return bytes(out)


def decode_labels(packet: bytes, offset: int) -> tuple[str, int]:
    """Read a (possibly compressed) name; returns (name, next-offset-after-name).

    Recursive resolvers compress repeated names with 0xC0 pointers, so the
    parser follows pointers while returning the offset right after the first
    name occurrence in the packet.
    """
    labels: list[str] = []
    end: int | None = None
    while True:
        if offset >= len(packet):
            raise IndexError("name runs past packet end")
        length = packet[offset]
        if length == 0:
            offset += 1
            if end is None:
                end = offset
            break
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(packet):
                raise IndexError("truncated compression pointer")
            pointer = ((length & 0x3F) << 8) | packet[offset + 1]
            if end is None:
                end = offset + 2
            offset = pointer
            continue
        if offset + 1 + length > len(packet):
            raise IndexError("label runs past packet end")
        labels.append(packet[offset + 1 : offset + 1 + length].decode("ascii"))
        offset += 1 + length
    return ".".join(labels), end


def build_query(name: str, query_id: int = 0x4242, qtype: int = 1) -> bytes:
    """Minimal DNS query with one A-record question."""
    header = struct.pack(">HHHHHH", query_id, 0x0100, 1, 0, 0, 0)
    return header + encode_labels(name) + struct.pack(">HH", qtype, 1)


def parse_query(packet: bytes) -> tuple[int, str, int]:
    """(id, qname, qtype) from a one-question DNS query."""
    query_id, _flags, qdcount = struct.unpack(">HHH", packet[:6])
    if qdcount != 1:
        raise ValueError("exactly one question expected")
    name, offset = decode_labels(packet, PROTO_HEADER)
    qtype, _qclass = struct.unpack(">HH", packet[offset : offset + 4])
    return query_id, name, qtype


def build_txt_reply(query: bytes, data: bytes, ttl: int = 60) -> bytes:
    """TXT answer for a query, split into several TXT records so a single
    round-trip can carry up to ~1 KB of upstream data (UDP-safe)."""
    query_id, name, qtype = parse_query(query)
    chunks = [data[i : i + 250] for i in range(0, len(data), 250)] or [b""]
    answer_name = encode_labels(name)
    header = struct.pack(
        ">HHHHHH",
        query_id,
        0x8580,  # QR + AA + RD + RA, NOERROR (AA marks us authoritative)
        1,
        len(chunks),
        0,
        0,
    )
    question = encode_labels(name) + struct.pack(">HH", qtype, 1)
    answers = b""
    for chunk in chunks:
        rdata = bytes([len(chunk)]) + chunk
        answers += answer_name + struct.pack(">HHIH", 16, 1, ttl, len(rdata)) + rdata
    return header + question + answers


def parse_txt_reply(packet: bytes) -> bytes:
    """Concatenate every TXT record from a DNS reply, or b'' when absent."""
    try:
        ancount = struct.unpack(">H", packet[6:8])[0]
    except struct.error:
        return b""
    offset = PROTO_HEADER
    try:
        _qname, offset = decode_labels(packet, offset)
    except (ValueError, IndexError):
        return b""
    offset += 4  # qtype + qclass
    out = b""
    for _ in range(ancount):
        try:
            _aname, offset = decode_labels(packet, offset)
            offset += 8  # type + class + ttl
            rdlength = struct.unpack(">H", packet[offset : offset + 2])[0]
            offset += 2
            data = packet[offset : offset + rdlength]
            offset += rdlength
        except (ValueError, IndexError, struct.error):
            break
        if data:
            out += data[1 : 1 + data[0]]
    return out


def connect_header(host: str, port: int) -> bytes:
    """Chunk 0: ``C <host> <port>``."""
    return f"C {host} {port}".encode("ascii")


def parse_connect_header(data: bytes) -> tuple[str, int]:
    """(host, port) from chunk 0; raises ValueError on bad input."""
    text = data.decode("ascii", errors="strict").strip()
    parts = text.split()
    if len(parts) != 3 or parts[0] != "C":
        raise ValueError("bad CONNECT header")
    return parts[1], int(parts[2])


def handle_query(query: bytes, upstream: dict[str, socket.socket]) -> bytes | None:
    """Server-side handler: open upstream on chunk 0, relay data both ways.

    ``upstream`` maps query_id -> open socket so sequential chunks reuse it.
    Returns None when the query must be ignored (no reply sent).
    """
    try:
        _query_id, name, _qtype = parse_query(query)
        labels = name.split(".")
        # qname = <stream_id>.<base32(payload)>.<domain>: the stream id survives
        # recursive resolvers, unlike the transaction id which is regenerated
        # at every hop.
        stream_id = labels[0]
        data = decode_chunk(labels[1])
    except (ValueError, UnicodeError, IndexError, struct.error):
        return None
    sock = upstream.get(stream_id)
    reply = b""
    if sock is None:
        if not data.startswith(b"C "):
            return None
        host, port = parse_connect_header(data)
        sock = socket.create_connection((host, port), timeout=10)
        upstream[stream_id] = sock
    else:
        if data:
            try:
                sock.sendall(data)
            except OSError:
                sock.close()
                upstream.pop(stream_id, None)
                return None
        try:
            sock.settimeout(2.0)
            reply = sock.recv(MAX_TXT)
            if not reply:  # upstream closed (EOF)
                sock.close()
                upstream.pop(stream_id, None)
                reply = b""
        except TimeoutError:
            reply = b""
    return build_txt_reply(query, reply)


def build_authority_reply(query: bytes, *, soa: bool = False) -> bytes:
    """NS/SOA answer for the delegated apex, so recursive resolvers accept the
    delegation instead of marking it lame (which turns into SERVFAIL)."""
    query_id, name, qtype = parse_query(query)
    zone = encode_labels("tun.cyberdefency.com")
    if soa:
        rdata = (
            encode_labels("ns1.cyberdefency.com")
            + encode_labels("hostmaster.cyberdefency.com")
            + struct.pack(">IIIII", 2026122101, 3600, 600, 86400, 60)
        )
        rtype = 6
    else:
        rdata = encode_labels("ns1.cyberdefency.com")
        rtype = 2
    header = struct.pack(">HHHHHH", query_id, 0x8580, 1, 0, 1, 0)
    question = encode_labels(name) + struct.pack(">HH", qtype, 1)
    authority = zone + struct.pack(">HHIH", rtype, 1, 60, len(rdata)) + rdata
    return header + question + authority


def serve(domain: str, bind: str = "0.0.0.0", port: int = 53) -> None:  # noqa: S104  # nosec B104
    """Authoritative DNS server loop for the delegated subdomain."""
    upstream: dict[str, socket.socket] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # systemd-resolved binds 127.0.0.53:53 on the same box; without
    # SO_REUSEADDR the wildcard bind fails with EADDRINUSE.
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((bind, port))
    while True:
        packet, peer = sock.recvfrom(4096)
        try:
            _qid, name, qtype = parse_query(packet)
        except (ValueError, IndexError):
            continue
        # Answer NS/SOA for the apex so resolvers accept the delegation.
        if name == domain:
            if qtype == 2:
                sock.sendto(build_authority_reply(packet), peer)
            elif qtype == 6:
                sock.sendto(build_authority_reply(packet, soa=True), peer)
            continue
        if not name.endswith(domain):
            continue
        try:
            reply = handle_query(packet, upstream)
        except (OSError, ValueError):
            reply = None
        if reply is not None:
            sock.sendto(reply, peer)


class DnsTunnel:
    """Client side: a half-duplex relay socket over DNS queries."""

    def __init__(self, domain: str, dns_server: str, timeout: float = 3.0):
        self.domain = domain
        self.dns_server = dns_server
        self.timeout = timeout
        # One stream uses one stream-id label, so the server can key its
        # upstream socket table by it across recursive resolvers (single-stream
        # prototype).
        self._stream = "00"
        self._qid = 0x1000
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.settimeout(timeout)

    def _roundtrip(self, chunk: bytes) -> bytes:
        name = f"{self._stream}.{encode_chunk(chunk)}.{self.domain}"
        self._qid = (self._qid + 1) & 0xFFFF
        self._sock.sendto(build_query(name, self._qid, qtype=16), (self.dns_server, 53))
        reply, _peer = self._sock.recvfrom(4096)
        return parse_txt_reply(reply)

    def connect(self, host: str, port: int) -> None:
        """Open the upstream connection through chunk 0."""
        self._roundtrip(connect_header(host, port))

    def send(self, data: bytes) -> bytes:
        """Send payload, return whatever the server read back."""
        out = b""
        for chunk in split_chunks(data):
            out += self._roundtrip(chunk)
        return out

    def close(self) -> None:
        self._sock.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", action="store_true", help="run the server")
    parser.add_argument("--domain", required=True, help="delegated subdomain")
    parser.add_argument("--dns", default="1.1.1.1", help="resolver for the client")
    parser.add_argument("--host", help="upstream host to tunnel (client)")
    parser.add_argument("--port", type=int, default=80, help="upstream port (client)")
    parser.add_argument("--data", help="payload to send once (client demo)")
    args = parser.parse_args()
    if args.server:
        serve(args.domain)
        return 0
    if not args.host or not args.data:
        parser.error("client mode needs --host and --data")
    tunnel = DnsTunnel(args.domain, args.dns)
    try:
        tunnel.connect(args.host, args.port)
        reply = tunnel.send(args.data.encode())
        print(reply.decode("utf-8", errors="replace"))
    finally:
        tunnel.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
