/**
 * TCP-over-DNS client transport (JS port of deploy/dnstunnel/dnstunnel.py).
 *
 * When the primary transports (REALITY/Trojan/Hysteria2) are all blocked but
 * plain DNS still resolves, this tunnels a byte stream inside TXT queries to a
 * subdomain delegated to our server (`tun.cyberdefency.com`).
 *
 * Wire format matches the Python server:
 *   qname = <stream_id>.<base32(chunk)>.<domain>
 *   chunk 0 = "C <host> <port>"; server replies with TXT records.
 *
 * This module targets the Node.js side of the Tauri client (raw UDP via
 * `dgram`); the browser webview has no UDP socket, so the Rust shell exposes a
 * `dns_tunnel` command that drives this same wire format. Tests run under
 * Node's built-in test runner.
 */
import dgram from "node:dgram";

const CHUNK = 120;
const MAX_TXT = 220;
const ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

export function base32Encode(buf) {
  let bits = 0;
  let value = 0;
  let out = "";
  for (const byte of buf) {
    value = (value << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      out += ALPHA[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += ALPHA[(value << (5 - bits)) & 31];
  return out;
}

export function base32Decode(str) {
  const s = String(str).toUpperCase().replace(/=+$/, "");
  let bits = 0;
  let value = 0;
  const out = [];
  for (const ch of s) {
    const idx = ALPHA.indexOf(ch);
    if (idx < 0) throw new Error("invalid base32");
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return Buffer.from(out);
}

export function encodeChunk(data) {
  return base32Encode(Buffer.from(data)).toLowerCase();
}

export function decodeChunk(text) {
  return base32Decode(String(text));
}

export function splitChunks(data, size = CHUNK) {
  const buf = Buffer.from(data);
  if (buf.length === 0) return [buf];
  const out = [];
  for (let i = 0; i < buf.length; i += size) out.push(buf.subarray(i, i + size));
  return out;
}

export function encodeLabels(host) {
  const parts = host.split(".");
  const out = [];
  for (const p of parts) {
    const raw = Buffer.from(p, "ascii");
    out.push(raw.length, ...raw);
  }
  out.push(0);
  return Buffer.from(out);
}

export function buildQuery(name, id = 0x4242, qtype = 16) {
  const header = Buffer.alloc(12);
  header.writeUInt16BE(id, 0);
  header.writeUInt16BE(0x0100, 2); // RD
  header.writeUInt16BE(1, 4); // qdcount
  const question = Buffer.concat([
    encodeLabels(name),
    Buffer.from([qtype >> 8, qtype & 0xff, 0, 1]),
  ]);
  return Buffer.concat([header, question]);
}

export function parseQuery(packet) {
  const id = packet.readUInt16BE(0);
  const qdcount = packet.readUInt16BE(4);
  if (qdcount !== 1) throw new Error("exactly one question expected");
  let offset = 12;
  const labels = [];
  while (packet[offset] !== 0) {
    const len = packet[offset];
    labels.push(packet.subarray(offset + 1, offset + 1 + len).toString("ascii"));
    offset += 1 + len;
  }
  offset += 1;
  const qtype = packet.readUInt16BE(offset);
  return { id, name: labels.join("."), qtype };
}

export function parseTxtReply(packet) {
  const ancount = packet.readUInt16BE(6);
  let offset = 12;
  // skip qname
  while (packet[offset] !== 0) offset += 1 + packet[offset];
  offset += 1 + 4; // qname + qtype/qclass
  let out = Buffer.alloc(0);
  for (let i = 0; i < ancount; i++) {
    // skip answer name (may be a pointer)
    if ((packet[offset] & 0xc0) === 0xc0) offset += 2;
    else {
      while (packet[offset] !== 0) offset += 1 + packet[offset];
      offset += 1;
    }
    offset += 8; // type + class + ttl
    const rdlength = packet.readUInt16BE(offset);
    offset += 2;
    const data = packet.subarray(offset, offset + rdlength);
    offset += rdlength;
    if (data.length > 0) {
      out = Buffer.concat([out, data.subarray(1, 1 + data[0])]);
    }
  }
  return out;
}

export function connectHeader(host, port) {
  return Buffer.from(`C ${host} ${port}`, "ascii");
}

/**
 * Client relay: one stream, half-duplex ping-pong over TXT queries.
 */
export class DnsTunnel {
  constructor(domain, dnsServer, { timeout = 8000, streamId = "00" } = {}) {
    this.domain = domain;
    this.dnsServer = dnsServer;
    this.timeout = timeout;
    this.streamId = streamId;
    this._qid = 0x1000;
    this._sock = dgram.createSocket("udp4");
  }

  _roundtrip(chunk) {
    const name = `${this.streamId}.${encodeChunk(chunk)}.${this.domain}`;
    this._qid = (this._qid + 1) & 0xffff;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(new Error("dns tunnel timeout")),
        this.timeout,
      );
      const onMessage = (msg) => {
        clearTimeout(timer);
        this._sock.removeListener("message", onMessage);
        resolve(parseTxtReply(msg));
      };
      this._sock.on("message", onMessage);
      this._sock.send(
        buildQuery(name, this._qid, 16),
        53,
        this.dnsServer,
        (err) => {
          if (err) {
            clearTimeout(timer);
            this._sock.removeListener("message", onMessage);
            reject(err);
          }
        },
      );
    });
  }

  async connect(host, port) {
    await this._roundtrip(connectHeader(host, port));
  }

  async send(data) {
    let out = Buffer.alloc(0);
    for (const chunk of splitChunks(data)) {
      out = Buffer.concat([out, await this._roundtrip(chunk)]);
    }
    return out;
  }

  close() {
    this._sock.close();
  }
}
