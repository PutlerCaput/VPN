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
 * @param {{ mux?: boolean, ech?: boolean }} [options] mux: smux multiplexing
 *   with padding; ech: encrypted client hello with PQ signature schemes.
 * @returns {Record<string, unknown>}
 */
export function outboundFor(link, options = {}) {
  const tag = "vpn";
  const params = link.params || {};
  let outbound;
  switch (link.core) {
    case "reality":
      outbound = {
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
      break;
    case "trojan-ws":
      outbound = {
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
      break;
    case "hysteria2":
      outbound = {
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
      break;
    case "shadowsocks":
      outbound = {
        type: "shadowsocks",
        tag,
        server: link.host,
        server_port: link.port,
        method: params.method,
        password: params.password,
      };
      break;
    default:
      throw new Error(`unsupported transport: ${link.core}`);
  }
  // smux multiplexes many streams inside one masked tunnel and pads the
  // packets, making flow patterns less recognisable; Hysteria2 multiplexes
  // natively.
  if (options.mux === true && link.core !== "hysteria2") {
    outbound.mux = { enabled: true, protocol: "smux", padding: true };
  }
  // ECH hides the SNI from DPI and can enable post-quantum signature
  // schemes; it applies to transports with a real TLS server (Trojan-WS/CDN).
  if (options.ech === true && link.core === "trojan-ws") {
    outbound.tls.ech = {
      enabled: true,
      pq_signature_schemes_enabled: true,
    };
  }
  return outbound;
}

/**
 * Full sing-box config: SOCKS inbound, VPN + direct outbounds, geo split route.
 * @param {LinkConfig} link
 * @param {{ localPort?: number, ruPackages?: string[] }} [options]
 * @returns {Record<string, unknown>}
 */
export function buildSingboxClientConfig(link, options = {}) {
  const geoSplit = buildGeoSplit({ ruPackages: options.ruPackages });
  const outboundOptions = {
    mux: options.mux === true,
    ech: options.ech === true,
  };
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
    outbounds: [
      outboundFor(link, outboundOptions),
      { type: "direct", tag: "direct" },
    ],
    route: {
      rules: geoSplit.rules,
      final: "vpn",
      ...(geoSplit.rule_set ? { rule_set: geoSplit.rule_set } : {}),
    },
  };
}
