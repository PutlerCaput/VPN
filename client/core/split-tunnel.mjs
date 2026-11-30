/**
 * Split tunneling for the client.
 *
 * Popular RU VPN apps (LibraVPN, Windscribe, Amnezia) route only the apps and
 * domains the user chooses through the tunnel, so banks, Gosuslugi and other
 * RU services keep working directly. This module produces sing-box-style route
 * rules and answers "should this host bypass the VPN?" for the UI.
 */

/** @typedef {{ bypass: string[], proxy: string[], strategy: 'bypass'|'proxy-only' }} SplitTunnel */

/**
 * Normalise a domain rule: lowercase, strip scheme/port, keep `*.` wildcard.
 * @param {string} rule
 * @returns {string}
 */
export function normalizeDomain(rule) {
  const value = String(rule || "").trim().toLowerCase();
  if (!value) return "";
  const withoutScheme = value.replace(/^[a-z0-9+.-]+:\/\//, "");
  const host = withoutScheme.split("/")[0].split(":")[0];
  return host;
}

/**
 * Does a host match a list of rules (exact or `*.suffix`)?
 * @param {string} host
 * @param {string[]} rules
 * @returns {boolean}
 */
export function hostMatches(host, rules) {
  const target = normalizeDomain(host);
  if (!target) return false;
  return rules.some((rule) => {
    const pattern = normalizeDomain(rule);
    if (!pattern) return false;
    if (pattern.startsWith("*.")) return target.endsWith(pattern.slice(1));
    return target === pattern;
  });
}

/**
 * Build a split-tunnel config.
 * @param {{ bypass?: string[], proxy?: string[], strategy?: 'bypass'|'proxy-only' }} [options]
 * @returns {SplitTunnel}
 */
export function buildSplitTunnel(options = {}) {
  const bypass = [...new Set((options.bypass ?? []).map(normalizeDomain).filter(Boolean))];
  const proxy = [...new Set((options.proxy ?? []).map(normalizeDomain).filter(Boolean))];
  const strategy = options.strategy === "proxy-only" ? "proxy-only" : "bypass";
  return { bypass, proxy, strategy };
}

/**
 * Convert the split-tunnel config to sing-box `route.rules`.
 * @param {SplitTunnel} tunnel
 * @returns {Array<Record<string, unknown>>}
 */
export function toSingboxRules(tunnel) {
  const rules = [];
  if (tunnel.strategy === "bypass" && tunnel.bypass.length > 0) {
    rules.push({ domain: tunnel.bypass, outbound: "direct" });
  }
  if (tunnel.strategy === "proxy-only" && tunnel.proxy.length > 0) {
    rules.push({ domain: tunnel.proxy, outbound: "vpn" });
    rules.push({ outbound: "direct" });
  }
  return rules;
}

/**
 * Should this host go through the VPN?
 * @param {string} host
 * @param {SplitTunnel} tunnel
 * @returns {boolean}
 */
export function shouldUseVpn(host, tunnel) {
  if (tunnel.strategy === "proxy-only") {
    return hostMatches(host, tunnel.proxy);
  }
  return !hostMatches(host, tunnel.bypass);
}
