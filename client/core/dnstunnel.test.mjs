import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildQuery,
  connectHeader,
  decodeChunk,
  encodeChunk,
  encodeLabels,
  parseQuery,
  parseTxtReply,
  splitChunks,
} from "./dnstunnel.mjs";

test("encode/decode chunk roundtrip", () => {
  for (const payload of [
    Buffer.from(""),
    Buffer.from("hello"),
    Buffer.from([0, 1, 2, 0xff]),
    Buffer.from("GET / HTTP/1.0\r\n\r\n"),
  ]) {
    assert.deepEqual(decodeChunk(encodeChunk(payload)), payload);
  }
});

test("encodeChunk is label-safe lowercase", () => {
  const e = encodeChunk(Buffer.from("test"));
  assert.equal(e, e.toLowerCase());
  assert.match(e, /^[a-z0-9]+$/);
});

test("splitChunks roundtrip", () => {
  const data = Buffer.from(Array.from({ length: 300 }, (_, i) => i % 256));
  assert.deepEqual(Buffer.concat(splitChunks(data)), data);
  assert.deepEqual(splitChunks(Buffer.alloc(0)), [Buffer.alloc(0)]);
  for (const c of splitChunks(data)) assert.ok(c.length <= 120);
});

test("buildQuery/parseQuery roundtrip", () => {
  const q = buildQuery("00.abc.tun.cyberdefency.com", 0x1234, 16);
  const { id, name, qtype } = parseQuery(q);
  assert.equal(id, 0x1234);
  assert.equal(name, "00.abc.tun.cyberdefency.com");
  assert.equal(qtype, 16);
});

test("encodeLabels builds wire labels", () => {
  assert.deepEqual(
    [...encodeLabels("a.bc")],
    [1, 0x61, 2, 0x62, 0x63, 0],
  );
});

test("parseTxtReply reads the first TXT payload", () => {
  // Hand-build a minimal TXT reply mirroring the Python server.
  const name = encodeLabels("00.abc.tun.cyberdefency.com");
  const header = Buffer.alloc(12);
  header.writeUInt16BE(0x1234, 0);
  header.writeUInt16BE(0x8580, 2);
  header.writeUInt16BE(1, 4); // qd
  header.writeUInt16BE(1, 6); // an
  const question = Buffer.concat([name, Buffer.from([0, 16, 0, 1])]);
  const answerName = Buffer.from([0xc0, 0x0c]); // pointer to qname
  const payload = Buffer.from("hi");
  const answer = Buffer.concat([
    answerName,
    Buffer.from([0, 16, 0, 1, 0, 0, 0, 60, 0, payload.length + 1]),
    Buffer.from([payload.length]),
    payload,
  ]);
  const pkt = Buffer.concat([header, question, answer]);
  assert.equal(parseTxtReply(pkt).toString(), "hi");
});

test("connectHeader format", () => {
  assert.equal(connectHeader("example.com", 443).toString(), "C example.com 443");
});
