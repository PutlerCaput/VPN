import assert from "node:assert/strict";
import { test } from "node:test";

import {
  GEOIP_RULE_SET_URL,
  GEOSITE_RULE_SET_URL,
  buildGeoSplit,
  isRussianDomain,
} from "./geo-split.mjs";

test("buildGeoSplit routes RU geoip/geosite direct and the rest via VPN", () => {
  const { rule_set, rules } = buildGeoSplit();
  assert.equal(rule_set.length, 2);
  assert.deepEqual(
    rule_set.map((entry) => entry.tag),
    ["geoip-ru", "geosite-ru"],
  );
  assert.equal(rule_set[0].url, GEOIP_RULE_SET_URL);
  assert.equal(rule_set[1].url, GEOSITE_RULE_SET_URL);
  assert.deepEqual(rules[0], {
    rule_set: ["geoip-ru", "geosite-ru"],
    outbound: "direct",
  });
  assert.deepEqual(rules[rules.length - 1], { outbound: "vpn" });
});

test("buildGeoSplit adds RU app packages directly", () => {
  const { rules } = buildGeoSplit({ ruPackages: ["ru.sberbank", "ru.yandex"] });
  const packages = rules.find((rule) => rule.package_name);
  assert.deepEqual(packages, {
    package_name: ["ru.sberbank", "ru.yandex"],
    outbound: "direct",
  });
});

test("buildGeoSplit honours custom tags and rule-set URLs", () => {
  const { rule_set, rules } = buildGeoSplit({
    geositeUrl: "https://x/gs.srs",
    geoipUrl: "https://x/gi.srs",
    directTag: "DIRECT",
    proxyTag: "PROXY",
  });
  assert.equal(rule_set[0].url, "https://x/gi.srs");
  assert.equal(rule_set[1].url, "https://x/gs.srs");
  assert.equal(rules[0].outbound, "DIRECT");
  assert.equal(rules[rules.length - 1].outbound, "PROXY");
});

test("buildGeoSplit prefers bundled local rule-sets", () => {
  const { rule_set } = buildGeoSplit({
    localPaths: { geoip: "/app/geoip-ru.srs", geosite: "/app/geosite-ru.srs" },
  });
  assert.equal(rule_set[0].type, "local");
  assert.equal(rule_set[0].path, "/app/geoip-ru.srs");
  assert.equal(rule_set[1].type, "local");
  assert.equal(rule_set[1].path, "/app/geosite-ru.srs");
});

test("isRussianDomain detects RU TLDs and explicit rules", () => {
  assert.equal(isRussianDomain("sberbank.ru"), true);
  assert.equal(isRussianDomain("gosuslugi.рф"), true);
  assert.equal(isRussianDomain("vk.com"), false);
  assert.equal(isRussianDomain(""), false);
  assert.equal(isRussianDomain("example.com", { ruDomains: ["example.com"] }), true);
  assert.equal(
    isRussianDomain("sub.example.com", { ruDomains: ["*.example.com"] }),
    true,
  );
});
