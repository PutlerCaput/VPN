import assert from "node:assert/strict";
import { test } from "node:test";

import { buildSingboxClientConfig, outboundFor } from "./singbox.mjs";

const VLESS = {
  protocol: "vless",
  core: "reality",
  host: "1.2.3.4",
  port: 443,
  user: "00000000-0000-4000-8000-000000000001",
  name: "NL1",
  params: {
    security: "reality",
    sni: "www.microsoft.com",
    pbk: "B",
    sid: "0a1b",
    fp: "chrome",
    flow: "xtls-rprx-vision",
  },
  raw: "",
};
const SS = {
  protocol: "ss",
  core: "shadowsocks",
  host: "1.2.3.4",
  port: 8388,
  user: "",
  name: "Outline",
  params: { method: "aes-256-gcm", password: "sec" + "ret" },
  raw: "",
};
const HY2 = {
  protocol: "hysteria2",
  core: "hysteria2",
  host: "1.2.3.4",
  port: 443,
  user: "secret",
  name: "HY2",
  params: { sni: "www.microsoft.com", obfs: "salamander", "obfs-password": "obfs" },
  raw: "",
};

test("outboundFor builds a REALITY vless outbound", () => {
  const outbound = outboundFor(VLESS);
  assert.equal(outbound.type, "vless");
  assert.equal(outbound.uuid, VLESS.user);
  assert.equal(outbound.flow, "xtls-rprx-vision");
  assert.equal(outbound.tls.reality.public_key, "B");
  assert.equal(outbound.tls.utls.fingerprint, "chrome");
});

test("outboundFor builds a Shadowsocks outbound", () => {
  const outbound = outboundFor(SS);
  assert.equal(outbound.type, "shadowsocks");
  assert.equal(outbound.method, "aes-256-gcm");
  assert.equal(outbound.password, "secret");
});

test("outboundFor builds a Hysteria2 outbound with obfs", () => {
  const outbound = outboundFor(HY2);
  assert.equal(outbound.type, "hysteria2");
  assert.equal(outbound.obfs.type, "salamander");
  assert.equal(outbound.obfs.password, "obfs");
  assert.deepEqual(outbound.tls.alpn, ["h3"]);
});

test("buildSingboxClientConfig routes RU direct and the rest via VPN", () => {
  const config = buildSingboxClientConfig(VLESS, { localPort: 2080 });
  assert.equal(config.inbounds[0].listen_port, 2080);
  assert.deepEqual(
    config.outbounds.map((outbound) => outbound.tag),
    ["vpn", "direct"],
  );
  assert.equal(config.route.final, "vpn");
  assert.deepEqual(config.route.rules[0], {
    rule_set: ["geoip-ru", "geosite-ru"],
    outbound: "direct",
  });
  assert.equal(config.route.rule_set.length, 2);
});

test("buildSingboxClientConfig includes RU app packages", () => {
  const config = buildSingboxClientConfig(VLESS, { ruPackages: ["ru.sberbank"] });
  const rule = config.route.rules.find((entry) => entry.package_name);
  assert.deepEqual(rule, { package_name: ["ru.sberbank"], outbound: "direct" });
});

test("reality over gRPC keeps the transport block", () => {
  const grpc = {
    ...VLESS,
    params: { ...VLESS.params, type: "grpc", serviceName: "svcname" },
  };
  const outbound = outboundFor(grpc);
  assert.deepEqual(outbound.transport, {
    type: "grpc",
    service_name: "svcname",
  });
});

test("trojan over ws keeps the transport block", () => {
  const outbound = outboundFor(TROJAN_WS);
  assert.equal(outbound.transport.type, "ws");
  assert.equal(outbound.transport.path, "/trojan");
});

const TROJAN_WS = {
  protocol: "trojan",
  core: "trojan-ws",
  host: "1.2.3.4",
  port: 8443,
  user: "secret",
  name: "TROJAN",
  params: { sni: "www.microsoft.com", host: "www.microsoft.com", path: "/trojan" },
  raw: "",
};

const TROJAN_XHTTP = {
  protocol: "trojan",
  core: "trojan-ws",
  host: "1.2.3.4",
  port: 8444,
  user: "secret",
  name: "XHTTP",
  params: { sni: "www.microsoft.com", host: "www.microsoft.com", path: "/xhttp", type: "xhttp" },
  raw: "",
};

test("trojan over xhttp keeps the split-http transport block", () => {
  const outbound = outboundFor(TROJAN_XHTTP);
  assert.equal(outbound.transport.type, "xhttp");
  assert.equal(outbound.transport.path, "/xhttp");
  assert.equal(outbound.transport.host, "www.microsoft.com");
});

test("mux option adds smux multiplexing with padding", () => {
  const config = buildSingboxClientConfig(VLESS, { mux: true });
  assert.deepEqual(config.outbounds[0].multiplex, {
    enabled: true,
    protocol: "smux",
    padding: true,
  });
  const ss = buildSingboxClientConfig(SS, { mux: true });
  assert.equal(ss.outbounds[0].multiplex.protocol, "smux");
});

test("muxConnections and muxStreams set the smux pool size", () => {
  const config = buildSingboxClientConfig(VLESS, {
    mux: true,
    muxConnections: 4,
    muxStreams: 4,
  });
  assert.deepEqual(config.outbounds[0].multiplex, {
    enabled: true,
    protocol: "smux",
    padding: true,
    max_connections: 4,
    min_streams: 4,
  });
});

test("hysteria2 keeps native multiplexing without mux option", () => {
  const config = buildSingboxClientConfig(HY2, { mux: true });
  assert.equal(config.outbounds[0].multiplex, undefined);
});

test("ech option enables encrypted client hello", () => {
  const config = buildSingboxClientConfig(TROJAN_WS, { ech: true });
  assert.deepEqual(config.outbounds[0].tls.ech, { enabled: true });
  const plain = buildSingboxClientConfig(TROJAN_WS);
  assert.equal(plain.outbounds[0].tls.ech, undefined);
});

test("tun inbound is added by default and can be disabled", () => {
  const withTun = buildSingboxClientConfig(VLESS);
  const tun = withTun.inbounds.find((inbound) => inbound.type === "tun");
  assert.ok(tun, "tun inbound expected");
  assert.equal(tun.auto_route, true);
  assert.equal(tun.stack, "mixed");
  const withoutTun = buildSingboxClientConfig(VLESS, { tun: false });
  assert.equal(withoutTun.inbounds.some((inbound) => inbound.type === "tun"), false);
});
