import { test } from "node:test";
import assert from "node:assert/strict";
import { rankByLatency, measureLatency } from "./ping.mjs";
import { parseLink } from "./subscription.mjs";

const a = parseLink("vless://uuid@1.1.1.1:443?type=tcp&security=reality#A");
const b = parseLink("trojan://uuid@2.2.2.2:443?security=tls#B");
const c = parseLink("vless://uuid@3.3.3.3:443?type=tcp&security=reality#C");

test("rankByLatency orders fastest first, unreachable last", async () => {
  const fake = {
    443: () => null,
  };
  const latencies = { "1.1.1.1": 40, "2.2.2.2": 15, "3.3.3.3": 80 };
  const measure = (host) => latencies[host];
  const ordered = await rankByLatency([a, b, c], { measure });
  assert.deepEqual(ordered.map((x) => x.name), ["B", "A", "C"]);
});

test("rankByLatency puts null (unreachable) after reachable", async () => {
  const measure = (host) => (host === "1.1.1.1" ? 10 : null);
  const ordered = await rankByLatency([b, a, c], { measure });
  assert.deepEqual(ordered.map((x) => x.name), ["A", "B", "C"]);
});

test("measureLatency returns null for an unroutable address", async () => {
  const result = await measureLatency("203.0.113.1", 443, 800);
  assert.equal(result, null);
});
