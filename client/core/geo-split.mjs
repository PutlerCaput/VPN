/**
 * Geo split tunneling for the client.
 *
 * Russian sites and apps must go out directly (they work without a VPN and
 * must not be slowed down or blocked by the exit), everything else goes
 * through the tunnel. The rules are emitted for sing-box so they work with the
 * same rule-set format Hiddify/sing-box already ship.
 *
 * Sources (SagerNet maintain the generated rule sets):
 *   - geosite-ru.srs — RU domains
 *   - geoip-ru.srs   — RU IP ranges
 */

export const GEOSITE_RULE_SET_URL =
  "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-ru.srs";
export const GEOIP_RULE_SET_URL =
  "https://raw.githubusercontent.com/SagerNet/sing-geoip/rule-set/geoip-ru.srs";

/**
 * @typedef {{
 *   rule_set: Array<Record<string, unknown>>,
 *   rules: Array<Record<string, unknown>>,
 * }} GeoSplit
 */

/**
 * Build sing-box route rules: RU → direct, everything else → VPN.
 *
 * Prefer ``localPaths`` (bundled .srs files): downloading rule-sets from GitHub
 * at startup fails on networks where GitHub is unreachable, and sing-box then
 * refuses to start.
 * @param {{
 *   geositeUrl?: string,
 *   geoipUrl?: string,
 *   localPaths?: { geoip: string, geosite: string },
 *   ruPackages?: string[],
 *   directTag?: string,
 *   proxyTag?: string,
 * }} [options]
 * @returns {GeoSplit}
 */
export function buildGeoSplit(options = {}) {
  const directTag = options.directTag || "direct";
  const proxyTag = options.proxyTag || "vpn";
  const ruPackages = [...new Set((options.ruPackages || []).filter(Boolean))];
  const local = options.localPaths;

  const rule_set = local
    ? [
        {
          tag: "geoip-ru",
          type: "local",
          format: "binary",
          path: local.geoip,
        },
        {
          tag: "geosite-ru",
          type: "local",
          format: "binary",
          path: local.geosite,
        },
      ]
    : [
        {
          tag: "geoip-ru",
          type: "remote",
          format: "binary",
          url: options.geoipUrl || GEOIP_RULE_SET_URL,
        },
        {
          tag: "geosite-ru",
          type: "remote",
          format: "binary",
          url: options.geositeUrl || GEOSITE_RULE_SET_URL,
        },
      ];

  const rules = [{ rule_set: ["geoip-ru", "geosite-ru"], outbound: directTag }];
  if (ruPackages.length > 0) {
    rules.push({ package_name: ruPackages, outbound: directTag });
  }
  rules.push({ outbound: proxyTag });
  return { rule_set, rules };
}

/**
 * Should this host be routed directly (RU) or through the VPN?
 * Used by the UI to explain the decision before sing-box is started.
 * @param {string} host
 * @param {{ ruDomains?: string[] }} [options]
 * @returns {boolean}
 */
export function isRussianDomain(host, options = {}) {
  const value = String(host || "").trim().toLowerCase();
  if (!value) return false;
  const ruTlds = [".ru", ".рф", ".su", ".by", ".kz"];
  if (ruTlds.some((tld) => value.endsWith(tld))) return true;
  const rules = (options.ruDomains || []).map((rule) =>
    String(rule).trim().toLowerCase(),
  );
  return rules.some((rule) =>
    rule.startsWith("*.") ? value.endsWith(rule.slice(1)) : value === rule,
  );
}
