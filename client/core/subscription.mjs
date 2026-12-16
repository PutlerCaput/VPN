/**
 * Subscription parsing for the cross-platform client.
 *
 * A subscription URL can return:
 *   - base64-encoded share links (the common case),
 *   - plain newline-separated share links,
 *   - a sing-box JSON config with ``outbounds``.
 *
 * The core is dependency-free so it runs unchanged in Node (tests) and in the
 * Tauri webview.
 */

const SHARE_SCHEMES = new Set(["vless", "trojan", "hysteria2", "ss"]);
const CORE_PRIORITY = {
  reality: 0,
  "trojan-ws": 1,
  hysteria2: 2,
  shadowsocks: 3,
  vless: 4,
};

/** @typedef {{ protocol: string, core: string, host: string, port: number, user: string, name: string, params: Record<string,string>, raw: string }} LinkConfig */

function base64Decode(text) {
  const normalised = String(text).replace(/\s+/g, "");
  if (typeof Buffer !== "undefined") {
    return Buffer.from(normalised, "base64").toString("utf8");
  }
  const binary = atob(normalised);
  const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function classify(params, protocol) {
  if (params.security === "reality") return "reality";
  if (params.type === "ws" || params.type === "xhttp") return "trojan-ws";
  return protocol;
}

/**
 * Parse an Outline-compatible Shadowsocks key: SIP002
 * (`ss://base64url(method:password)@host:port#name`) or the legacy
 * `ss://base64(method:password@host:port)` form.
 * @param {string} trimmed
 * @returns {LinkConfig | null}
 */
function parseSsLink(trimmed) {
  const body = trimmed.replace(/^ss:\/\//i, "");
  const hashIndex = body.indexOf("#");
  const name =
    hashIndex >= 0 ? decodeURIComponent(body.slice(hashIndex + 1)) : "";
  const payload = hashIndex >= 0 ? body.slice(0, hashIndex) : body;
  let creds;
  let hostport;
  if (payload.includes("@")) {
    const separator = payload.indexOf("@");
    const decoded = base64Decode(payload.slice(0, separator));
    const colon = decoded.indexOf(":");
    if (colon < 1) return null;
    creds = [decoded.slice(0, colon), decoded.slice(colon + 1)];
    hostport = payload.slice(separator + 1);
  } else {
    const decoded = base64Decode(payload);
    const at = decoded.lastIndexOf("@");
    if (at < 1) return null;
    const colon = decoded.slice(0, at).indexOf(":");
    if (colon < 1) return null;
    creds = [decoded.slice(0, colon), decoded.slice(colon + 1, at)];
    hostport = decoded.slice(at + 1);
  }
  const portColon = hostport.lastIndexOf(":");
  if (portColon < 1) return null;
  const host = hostport.slice(0, portColon);
  const port = Number(hostport.slice(portColon + 1) || 8388);
  if (!host || !Number.isInteger(port) || port < 1 || port > 65535) {
    return null;
  }
  return {
    protocol: "ss",
    core: "shadowsocks",
    host,
    port,
    user: "",
    name,
    params: { method: creds[0], password: creds[1] },
    raw: trimmed,
  };
}

/**
 * Parse one share link. Returns ``null`` when the link is not a supported
 * VLESS/Trojan/Hysteria2/Shadowsocks URL.
 * @param {string} link
 * @returns {LinkConfig | null}
 */
export function parseLink(link) {
  const trimmed = String(link || "").trim();
  if (!trimmed) return null;
  if (/^ss:\/\//i.test(trimmed)) return parseSsLink(trimmed);
  let url;
  try {
    url = new URL(trimmed);
  } catch {
    return null;
  }
  const protocol = url.protocol.replace(":", "").toLowerCase();
  if (!SHARE_SCHEMES.has(protocol)) return null;
  const params = Object.fromEntries(url.searchParams.entries());
  const port = url.port ? Number(url.port) : 443;
  if (!url.hostname || !Number.isInteger(port) || port < 1 || port > 65535) {
    return null;
  }
  return {
    protocol,
    core: classify(params, protocol),
    host: url.hostname,
    port,
    user: decodeURIComponent(url.username),
    name: decodeURIComponent(url.hash.replace(/^#/, "")),
    params,
    raw: trimmed,
  };
}

function parseSingboxJson(text) {
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    return [];
  }
  const outbounds = Array.isArray(parsed?.outbounds) ? parsed.outbounds : [];
  const configs = [];
  for (const outbound of outbounds) {
    if (!outbound || typeof outbound !== "object") continue;
    const type = String(outbound.type || "").toLowerCase();
    if (!SHARE_SCHEMES.has(type)) continue;
    const server = outbound.server || "";
    const port = Number(outbound.server_port || 443);
    const user =
      type === "vless" ? outbound.uuid : outbound.password || "";
    if (!server || !user) continue;
    const tls = outbound.tls || {};
    const reality = tls.reality || {};
    const utls = tls.utls || {};
    const params = {
      ...(tls.server_name ? { sni: tls.server_name } : {}),
      ...(utls.fingerprint ? { fp: utls.fingerprint } : {}),
      ...(reality.public_key ? { pbk: reality.public_key } : {}),
      ...(reality.short_id ? { sid: reality.short_id } : {}),
    };
    const core = reality.public_key
      ? "reality"
      : outbound.transport?.type === "ws"
        ? "trojan-ws"
        : type;
    configs.push({
      protocol: type,
      core,
      host: String(server),
      port: Number.isInteger(port) ? port : 443,
      user: String(user),
      name: String(outbound.tag || ""),
      params,
      raw: "",
    });
  }
  return configs;
}

/**
 * Parse a subscription payload into a flat list of configs.
 * @param {string} payload
 * @returns {LinkConfig[]}
 */
export function parseSubscription(payload) {
  const text = String(payload || "").trim();
  if (!text) return [];
  if (text.startsWith("{")) {
    return parseSingboxJson(text);
  }
  let body = text;
  if (!body.includes("://")) {
    try {
      body = base64Decode(body).trim();
    } catch {
      return [];
    }
  }
  return body
    .split(/\r?\n/)
    .map(parseLink)
    .filter((config) => config !== null);
}

/**
 * Order configs for failover: REALITY first, then Trojan-WS, then Hysteria2.
 * An optional ``preferredHost`` bubbles that endpoint to the front.
 * @param {LinkConfig[]} configs
 * @param {{ preferredHost?: string }} [options]
 * @returns {LinkConfig[]}
 */
export function orderForFailover(configs, options = {}) {
  const preferred = options.preferredHost;
  return [...configs].sort((a, b) => {
    if (preferred) {
      const aPref = a.host === preferred ? 0 : 1;
      const bPref = b.host === preferred ? 0 : 1;
      if (aPref !== bPref) return aPref - bPref;
    }
    const aPriority = CORE_PRIORITY[a.core] ?? 99;
    const bPriority = CORE_PRIORITY[b.core] ?? 99;
    return aPriority - bPriority;
  });
}
