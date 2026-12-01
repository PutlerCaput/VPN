/**
 * Build a sing-box client configuration from a parsed share link plus the geo
 * split rules, so the client actually applies "RU direct / world via VPN".
 *
 * The UI sends this JSON to the Tauri shell, which writes it and starts
 * ``sing-box run -c <file>``.
 */

import { buildGeoSplit } from "./geo-split.mjs";

const DEFAULT_LOCAL_PORT = 1080;

/**
 * @typedef {import('./subscription.mjs').LinkConfig} LinkConfig
 */

/**
 * Convert one link into the matching sing-box outbound.
 * @param {LinkConfig} link
 * @returns {Record<string, unknown>}
 */
export function outboundFor(link) {
  const tag = "vpn";
  const params = link.params || {};
  switch (link.core) {
    case "reality":
      return {
        type: "vless",
        tag,
        server: link.host,
        server_port: link.port,
        uuid: link.user,
        flow: params.flow,
        tls: {
          enabled: true,
          server_name: params.sni,
          utls: { enabled: true, fingerprint: params.fp || "chrome" },
          reality: {
            enabled: true,
            public_key: params.pbk,
            short_id: params.sid,
          },
        },
      };
    case "trojan-ws":
      return {
        type: "trojan",
        tag,
        server: link.host,
        server_port: link.port,
        password: link.user,
        tls: { enabled: true, server_name: params.sni || params.host },
        transport: {
          type: "ws",
          path: params.path || "/",
          headers: { Host: params.host || params.sni || link.host },
        },
      };
    case "hysteria2":
      return {
        type: "hysteria2",
        tag,
        server: link.host,
        server_port: link.port,
        password: link.user,
        tls: { enabled: true, server_name: params.sni },
        ...(params["obfs-password"]
          ? {
              obfs: {
                type: params.obfs || "salamander",
                password: params["obfs-password"],
              },
            }
          : {}),
      };
    case "shadowsocks":
      return {
        type: "shadowsocks",
        tag,
        server: link.host,
        server_port: link.port,
        method: params.method,
        password: params.password,
      };
    default:
      throw new Error(`unsupported transport: ${link.core}`);
  }
}

/**
 * Full sing-box config: SOCKS inbound, VPN + direct outbounds, geo split route.
 * @param {LinkConfig} link
 * @param {{ localPort?: number, ruPackages?: string[] }} [options]
 * @returns {Record<string, unknown>}
 */
export function buildSingboxClientConfig(link, options = {}) {
  const geoSplit = buildGeoSplit({ ruPackages: options.ruPackages });
  return {
    log: { level: "warn" },
    inbounds: [
      {
        type: "socks",
        tag: "socks-in",
        listen: "127.0.0.1",
        listen_port: options.localPort ?? DEFAULT_LOCAL_PORT,
      },
    ],
    outbounds: [outboundFor(link), { type: "direct", tag: "direct" }],
    route: {
      rules: geoSplit.rules,
      final: "vpn",
      ...(geoSplit.rule_set ? { rule_set: geoSplit.rule_set } : {}),
    },
  };
}
