import assert from "node:assert/strict";
import { test } from "node:test";

import { KillSwitch, killSwitchAllowsTraffic } from "./kill-switch.mjs";

test("disabled kill switch always allows traffic", () => {
  const ks = new KillSwitch({ enabled: false, tunnelUp: false });
  assert.equal(ks.state, "disabled");
  assert.equal(ks.trafficAllowed, true);
});

test("enabled kill switch allows traffic while the tunnel is up", () => {
  const ks = new KillSwitch({ enabled: true, tunnelUp: true });
  assert.equal(ks.state, "connected");
  assert.equal(ks.trafficAllowed, true);
});

test("enabled kill switch blocks traffic when the tunnel drops", () => {
  const ks = new KillSwitch({ enabled: true, tunnelUp: true });
  ks.markTunnel(false);
  assert.equal(ks.state, "blocked");
  assert.equal(ks.trafficAllowed, false);
});

test("toggling the switch emits state transitions", () => {
  const ks = new KillSwitch({ enabled: false });
  const states = [];
  const unsubscribe = ks.onChange((state) => states.push(state));

  ks.setEnabled(true); // disabled -> blocked (tunnel never came up)
  ks.markTunnel(true); // blocked -> connected
  ks.markTunnel(false); // connected -> blocked
  ks.setEnabled(false); // blocked -> disabled
  unsubscribe();

  assert.deepEqual(states, ["blocked", "connected", "blocked", "disabled"]);
});

test("no duplicate events when the value does not change", () => {
  const ks = new KillSwitch({ enabled: true, tunnelUp: true });
  const states = [];
  ks.onChange((state) => states.push(state));
  ks.markTunnel(true);
  ks.setEnabled(true);
  assert.deepEqual(states, []);
});

test("unsubscribed listeners stop receiving events", () => {
  const ks = new KillSwitch({ enabled: true, tunnelUp: true });
  let calls = 0;
  const unsubscribe = ks.onChange(() => (calls += 1));
  unsubscribe();
  ks.markTunnel(false);
  assert.equal(calls, 0);
});

test("killSwitchAllowsTraffic mirrors the instance semantics", () => {
  assert.equal(killSwitchAllowsTraffic({ enabled: false, tunnelUp: false }), true);
  assert.equal(killSwitchAllowsTraffic({ enabled: true, tunnelUp: true }), true);
  assert.equal(killSwitchAllowsTraffic({ enabled: true, tunnelUp: false }), false);
});
