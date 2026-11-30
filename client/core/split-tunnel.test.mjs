import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildSplitTunnel,
  hostMatches,
  normalizeDomain,
  shouldUseVpn,
  toSingboxRules,
} from "./split-tunnel.mjs";

test("normalizeDomain lowers, strips scheme, port and path", () => {
  assert.equal(normalizeDomain("https://Example.COM:443/path?x=1"), "example.com");
  assert.equal(normalizeDomain("  SBERBANK.RU "), "sberbank.ru");
  assert.equal(normalizeDomain("*.gosuslugi.ru"), "*.gosuslugi.ru");
  assert.equal(normalizeDomain(""), "");
});

test("hostMatches supports exact and wildcard rules", () => {
  assert.equal(hostMatches("sberbank.ru", ["sberbank.ru"]), true);
  assert.equal(hostMatches("online.sberbank.ru", ["sberbank.ru"]), false);
  assert.equal(hostMatches("online.sberbank.ru", ["*.sberbank.ru"]), true);
  assert.equal(hostMatches("sberbank.ru", ["*.sberbank.ru"]), false);
  assert.equal(hostMatches("google.com", ["sberbank.ru"]), false);
});

test("buildSplitTunnel deduplicates and defaults to bypass strategy", () => {
  const tunnel = buildSplitTunnel({ bypass: ["gosuslugi.ru", "GOSUSLUGI.RU", "*.mos.ru"] });
  assert.deepEqual(tunnel.bypass, ["gosuslugi.ru", "*.mos.ru"]);
  assert.equal(tunnel.strategy, "bypass");
});

test("toSingboxRules routes bypass domains direct", () => {
  const rules = toSingboxRules(buildSplitTunnel({ bypass: ["gosuslugi.ru"] }));
  assert.deepEqual(rules, [{ domain: ["gosuslugi.ru"], outbound: "direct" }]);
});

test("toSingboxRules for proxy-only keeps everything else direct", () => {
  const rules = toSingboxRules(
    buildSplitTunnel({ proxy: ["youtube.com"], strategy: "proxy-only" }),
  );
  assert.deepEqual(rules, [
    { domain: ["youtube.com"], outbound: "vpn" },
    { outbound: "direct" },
  ]);
});

test("shouldUseVpn in bypass mode excludes listed domains", () => {
  const tunnel = buildSplitTunnel({ bypass: ["sberbank.ru", "*.gosuslugi.ru"] });
  assert.equal(shouldUseVpn("sberbank.ru", tunnel), false);
  assert.equal(shouldUseVpn("lk.gosuslugi.ru", tunnel), false);
  assert.equal(shouldUseVpn("youtube.com", tunnel), true);
});

test("shouldUseVpn in proxy-only mode includes only listed domains", () => {
  const tunnel = buildSplitTunnel({ proxy: ["youtube.com"], strategy: "proxy-only" });
  assert.equal(shouldUseVpn("youtube.com", tunnel), true);
  assert.equal(shouldUseVpn("sberbank.ru", tunnel), false);
});
