# Transports — DPI-resistant transport bundle

Renders, per exit node, a multi-protocol server config so a client can fall back
when one transport is throttled by TSPU:

| Transport | Server | Port | Purpose |
|---|---|---|---|
| VLESS + REALITY + Vision | Xray | 443/TCP | primary; uTLS fingerprint rotation |
| Trojan + WebSocket | Xray | 8443/TCP | CDN fallback (origin behind Cloudflare) |
| Hysteria2 | sing-box | 443/UDP | out-of-band UDP fallback |

SNI rotation and uTLS fingerprints are emitted as client links (`links.txt`) so
the ML failover engine can rotate `sni` / `fp` / `transport` / `endpoint` without
regenerating server configs.

## Inventory

```json
{
  "nodes": [
    {
      "name": "nl1",
      "address": "203.0.113.10",
      "cover": "www.microsoft.com",
      "sni_rotation": ["www.google.com", "www.apple.com"],
      "fingerprints": ["chrome", "firefox"]
    }
  ],
  "trojan_ws_path": "/trojan",
  "hysteria2_port": 443
}
```

- `address` must be a public IPv4 address.
- `cover` and `sni_rotation` must be valid DNS host names.
- `fingerprints` is a subset of `chrome`, `firefox`, `safari`, `edge`, `random`.

## Usage

```sh
python -m deploy.transports.generate \
  --inventory /root/inventory-transports.json \
  --output /root/transports-bundle
```

Output is created with `0700` directories and `0600` files and **must stay
outside the public Git repository**. The generator never contacts a server and
never prints keys, UUIDs or links.

Hysteria2 needs a real TLS certificate; place `cert.pem` / `key.pem` in
`<node>/tls/` (the sing-box compose mounts it read-only).

## Validation

Rendered configs are checked offline in `tests/test_transports_generate.py`.
On a node with the pinned images:

```sh
docker run --rm -v "$PWD/xray-config.json:/c.json" ghcr.io/xtls/xray-core:26.11.9 run -test -c /c.json
docker run --rm -v "$PWD/singbox-config.json:/c.json" ghcr.io/sagernet/sing-box:v1.11.0 check -c /c.json
```

Nothing here is installed or validated against real VPS by this module.
