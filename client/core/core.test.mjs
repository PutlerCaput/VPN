import assert from "node:assert/strict";
import { test } from "node:test";

import { FailoverRunner } from "./failover.mjs";
import { orderForFailover, parseLink, parseSubscription } from "./subscription.mjs";

const VLESS =
  "vless://00000000-0000-4000-8000-000000000001@1.2.3.4:443" +
  "?security=reality&sni=www.microsoft.com&pbk=B&sid=0a1b2c3d&fp=chrome" +
  "&type=tcp&flow=xtls-rprx-vision#NL1";
const TROJAN =
  "trojan://secret@1.2.3.4:8443?security=tls&type=ws&path=%2Ftrojan" +
  "&host=www.microsoft.com#TROJAN";
const HY2 =
  "hysteria2://secret@1.2.3.4:443/?sni=www.microsoft.com&obfs=salamander" +
  "&obfs-password=obfs#HY2";

test("parseLink classifies a REALITY vless link", () => {
  const config = parseLink(VLESS);
  assert.ok(config);
  assert.equal(config.protocol, "vless");
  assert.equal(config.core, "reality");
  assert.equal(config.host, "1.2.3.4");
  assert.equal(config.port, 443);
  assert.equal(config.params.sni, "www.microsoft.com");
  assert.equal(config.params.fp, "chrome");
  assert.equal(config.name, "NL1");
});

test("parseLink classifies a Trojan WebSocket link", () => {
  const config = parseLink(TROJAN);
  assert.ok(config);
  assert.equal(config.protocol, "trojan");
  assert.equal(config.core, "trojan-ws");
  assert.equal(config.port, 8443);
  assert.equal(config.params.path, "/trojan");
  assert.equal(config.user, "secret");
});

test("parseLink classifies a Hysteria2 link", () => {
  const config = parseLink(HY2);
  assert.ok(config);
  assert.equal(config.protocol, "hysteria2");
  assert.equal(config.core, "hysteria2");
  assert.equal(config.params.obfs, "salamander");
});

test("parseLink rejects unknown schemes and garbage", () => {
  assert.equal(parseLink("https://example.com"), null);
  assert.equal(parseLink("not a url"), null);
  assert.equal(parseLink(""), null);
});

test("parseSubscription decodes a base64 subscription", () => {
  const body = [VLESS, TROJAN, HY2].join("\n");
  const encoded = Buffer.from(body, "utf8").toString("base64");
  const configs = parseSubscription(encoded);
  assert.equal(configs.length, 3);
});

test("parseSubscription reads plain newline links", () => {
  const configs = parseSubscription([VLESS, TROJAN].join("\r\n"));
  assert.equal(configs.length, 2);
});

test("parseSubscription maps sing-box outbounds", () => {
  const payload = JSON.stringify({
    outbounds: [
      {
        type: "vless",
        tag: "reality",
        server: "1.2.3.4",
        server_port: 443,
        uuid: "00000000-0000-4000-8000-000000000001",
        tls: {
          server_name: "www.microsoft.com",
          utls: { fingerprint: "chrome" },
          reality: { public_key: "B", short_id: "0a1b" },
        },
      },
      { type: "direct", tag: "direct" },
    ],
  });
  const configs = parseSubscription(payload);
  assert.equal(configs.length, 1);
  assert.equal(configs[0].core, "reality");
  assert.equal(configs[0].params.fp, "chrome");
});

test("parseSubscription returns [] for an empty body", () => {
  assert.deepEqual(parseSubscription(""), []);
  assert.deepEqual(parseSubscription("   "), []);
});

test("orderForFailover prefers REALITY, then Trojan-WS, then Hysteria2", () => {
  const configs = [parseLink(HY2), parseLink(TROJAN), parseLink(VLESS)].filter(
    (config) => config !== null,
  );
  const ordered = orderForFailover(configs);
  assert.deepEqual(
    ordered.map((config) => config.core),
    ["reality", "trojan-ws", "hysteria2"],
  );
});

test("orderForFailover bubbles a preferred host to the front", () => {
  const a = parseLink(VLESS);
  const b = parseLink(TROJAN);
  assert.ok(a && b);
  const ordered = orderForFailover([b, a], { preferredHost: "1.2.3.4" });
  assert.equal(ordered[0].host, "1.2.3.4");
});

test("FailoverRunner.connect walks configs until one succeeds", async () => {
  const tried = [];
  const runner = new FailoverRunner(
    [parseLink(VLESS), parseLink(TROJAN)],
    async (config) => {
      tried.push(config.core);
      return config.core === "trojan-ws";
    },
  );
  const chosen = await runner.connect();
  assert.ok(chosen);
  assert.equal(chosen.core, "trojan-ws");
  assert.deepEqual(tried, ["reality", "trojan-ws"]);
  assert.equal(runner.attempts, 2);
});

test("FailoverRunner.switchToNext skips the active config", async () => {
  const runner = new FailoverRunner(
    [parseLink(VLESS), parseLink(TROJAN), parseLink(HY2)],
    async (config) => config.core !== "reality",
  );
  await runner.connect();
  assert.equal(runner.current?.core, "trojan-ws");
  const next = await runner.switchToNext();
  assert.equal(next?.core, "hysteria2");
});

test("FailoverRunner.switchToNext returns null when everything fails", async () => {
  const runner = new FailoverRunner([parseLink(VLESS), parseLink(TROJAN)], async () => {
    return false;
  });
  assert.equal(await runner.connect(), null);
  assert.equal(await runner.switchToNext(), null);
  assert.equal(runner.activeIndex, -1);
});

test("FailoverRunner.connect tolerates connectFn throwing", async () => {
  const runner = new FailoverRunner([parseLink(VLESS), parseLink(TROJAN)], async (config) => {
    if (config.core === "reality") throw new Error("boom");
    return true;
  });
  const chosen = await runner.connect();
  assert.equal(chosen?.core, "trojan-ws");
});

test("parseLink parses Outline SIP002 ss:// keys", () => {
  const userinfo = Buffer.from("aes-256-gcm:secret").toString("base64url");
  const config = parseLink(`ss://${userinfo}@1.2.3.4:8388#Outline`);
  assert.ok(config);
  assert.equal(config.protocol, "ss");
  assert.equal(config.core, "shadowsocks");
  assert.equal(config.host, "1.2.3.4");
  assert.equal(config.port, 8388);
  assert.equal(config.params.method, "aes-256-gcm");
  assert.equal(config.params.password, "secret");
  assert.equal(config.name, "Outline");
});

test("parseLink parses legacy ss:// keys", () => {
  const body = Buffer.from("aes-256-gcm:pw@1.2.3.4:8388").toString("base64");
  const config = parseLink(`ss://${body}#Legacy`);
  assert.ok(config);
  assert.equal(config.core, "shadowsocks");
  assert.equal(config.params.method, "aes-256-gcm");
  assert.equal(config.params.password, "pw");
  assert.equal(config.host, "1.2.3.4");
});

test("parseLink rejects malformed ss:// keys", () => {
  assert.equal(parseLink("ss://not-base64"), null);
  assert.equal(parseLink("ss://"), null);
});

test("orderForFailover ranks shadowsocks after hysteria2", () => {
  const userinfo = Buffer.from("aes-256-gcm:secret").toString("base64url");
  const ss = parseLink(`ss://${userinfo}@1.2.3.4:8388#Outline`);
  const ordered = orderForFailover([ss, parseLink(VLESS)].filter(Boolean));
  assert.deepEqual(
    ordered.map((config) => config.core),
    ["reality", "shadowsocks"],
  );
});
