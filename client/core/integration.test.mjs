import assert from "node:assert/strict";
import { test } from "node:test";

import { FailoverRunner } from "./failover.mjs";
import { KillSwitch } from "./kill-switch.mjs";
import { buildSplitTunnel, shouldUseVpn } from "./split-tunnel.mjs";
import { orderForFailover, parseSubscription } from "./subscription.mjs";

const VLESS =
  "vless://00000000-0000-4000-8000-000000000001@1.2.3.4:443" +
  "?security=reality&sni=www.microsoft.com&pbk=B&sid=0a1b&fp=chrome" +
  "&type=tcp&flow=xtls-rprx-vision#NL1";
const TROJAN =
  "trojan://secret@1.2.3.4:8443?security=tls&type=ws&path=%2Ftrojan#TROJAN";
const HY2 =
  "hysteria2://secret@1.2.3.4:443/?sni=www.microsoft.com&obfs=salamander#HY2";

/**
 * End-to-end flow the UI performs: load subscription, order transports, connect
 * with failover, then enforce split tunneling and the kill switch.
 */
test("full client flow: subscription -> failover -> split tunnel -> kill switch", async () => {
  // 1. Subscription arrives base64-encoded (what a real panel returns).
  const payload = Buffer.from([VLESS, TROJAN, HY2].join("\n"), "utf8").toString("base64");
  const configs = parseSubscription(payload);
  assert.equal(configs.length, 3);

  // 2. REALITY is preferred, then Trojan-WS, then Hysteria2.
  const ordered = orderForFailover(configs);
  assert.deepEqual(
    ordered.map((config) => config.core),
    ["reality", "trojan-ws", "hysteria2"],
  );

  // 3. REALITY is blocked from this network, so failover moves to Trojan-WS.
  const runner = new FailoverRunner(ordered, async (config) => config.core !== "reality");
  const chosen = await runner.connect();
  assert.ok(chosen);
  assert.equal(chosen.core, "trojan-ws");
  assert.equal(runner.attempts, 2);

  // 4. Split tunneling keeps RU banks off the tunnel.
  const tunnel = buildSplitTunnel({ bypass: ["sberbank.ru", "*.gosuslugi.ru"] });
  assert.equal(shouldUseVpn("sberbank.ru", tunnel), false);
  assert.equal(shouldUseVpn("lk.gosuslugi.ru", tunnel), false);
  assert.equal(shouldUseVpn("youtube.com", tunnel), true);

  // 5. Kill switch blocks traffic while the tunnel is down, unblocks when up.
  const killSwitch = new KillSwitch({ enabled: true, tunnelUp: true });
  assert.equal(killSwitch.trafficAllowed, true);
  killSwitch.markTunnel(false);
  assert.equal(killSwitch.state, "blocked");
  assert.equal(killSwitch.trafficAllowed, false);
  killSwitch.markTunnel(true);
  assert.equal(killSwitch.state, "connected");
  assert.equal(killSwitch.trafficAllowed, true);
});
