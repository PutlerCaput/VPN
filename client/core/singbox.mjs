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
 * Transport block for links that carry a non-default transport (Hiddify ships
 * REALITY over gRPC and Trojan/WS over WebSocket).
 * @param {Record<string,string>} params
 * @returns {Record<string, unknown> | null}
 */
function transportFor(params) {
  const kind = String(params.type || "").toLowerCase();
  if (kind === "grpc") {
    return {
      type: "grpc",
      service_name: params.serviceName || params.servicename || "",
    };
  }
  if (kind === "ws") {
    const host = params.host || params.sni;
    return {
      type: "ws",
      path: params.path || "/",
      ...(host ? { headers: { Host: host } } : {}),
    };
  }
  if (kind === "http" || kind === "h2") {
    return { type: "http", path: params.path || "/" };
  }
  if (kind === "xhttp") {
    return {
      type: "xhttp",
      path: params.path || "/",
      ...(params.host ? { host: params.host } : {}),
    };
  }
  return null;
}

/**
 * Convert one link into the matching sing-box outbound.
 * @param {LinkConfig} link
 * @param {{ mux?: boolean, ech?: boolean, muxConnections?: number, muxStreams?: number }} [options]
 *   mux: smux multiplexing with padding; muxConnections / muxStreams: the
 *   smux pool size (max_connections / min_streams) to sum several TCP
 *   sessions under per-connection throttling; ech: encrypted client hello.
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
        transport:
          transportFor(params) || {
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
        tls: { enabled: true, server_name: params.sni, alpn: ["h3"] },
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
  const transport = transportFor(params);
  if (transport) {
    outbound.transport = transport;
  }
  // smux multiplexes many streams inside one masked tunnel and pads the
  // packets, making flow patterns less recognisable; Hysteria2 multiplexes
  // natively.
  if (options.mux === true && link.core !== "hysteria2") {
    const multiplex = { enabled: true, protocol: "smux", padding: true };
    if (typeof options.muxConnections === "number") {
      multiplex.max_connections = options.muxConnections;
    }
    if (typeof options.muxStreams === "number") {
      multiplex.min_streams = options.muxStreams;
    }
    outbound.multiplex = multiplex;
  }
  // ECH hides the SNI from DPI; sing-box 1.13+ enables post-quantum key
  // exchange by default, so no extra flag is needed.
  if (options.ech === true && link.core === "trojan-ws") {
    outbound.tls.ech = { enabled: true };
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
  const geoSplit =
    options.geoSplit === false
      ? { rules: [] }
      : buildGeoSplit({ ruPackages: options.ruPackages });
  const outboundOptions = {
    mux: options.mux === true,
    ech: options.ech === true,
    muxConnections: options.muxConnections,
    muxStreams: options.muxStreams,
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
      // System-wide mode: a userspace TUN routes the whole machine through the
      // tunnel (RU stays direct via route rules). stack "mixed" needs no
      // third-party driver; administrator rights are still required on Windows.
      ...(options.tun !== false
        ? [
            {
              type: "tun",
              tag: "tun-in",
              address: ["172.19.0.1/30", "fdfe:dcba:9876::1/126"],
              auto_route: true,
              strict_route: false,
              stack: "mixed",
              mtu: 9000,
            },
          ]
        : []),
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
