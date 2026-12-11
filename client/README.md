# Client — Cyberdefency desktop app (Windows)

A desktop client in three layers:

| Layer | Path | Needs | Purpose |
|---|---|---|---|
| Core | `core/*.mjs` | nothing | subscription parsing, failover order, sing-box config (TUN + geo-split) |
| UI | `ui/index.html` | nothing | подписка, подключение, тумблеры, IP, лог |
| Shell | `src-tauri/` | Rust + Tauri 2 | окно, трей, sidecar sing-box, kill-switch, автозапуск |

## Features

- System-wide mode (userspace TUN) with the RU-direct / world-via-VPN geo split;
- failover REALITY → Trojan-WS → Hysteria2, manual «Следующий транспорт» and
  automatic switch when the sidecar dies or a probe fails;
- kill switch (Windows firewall: only sing-box may go out);
- autostart on Windows logon, tray menu, close-to-tray;
- subscription auto-refresh every 30 minutes, external IP check;
- NSIS installer bundling the sing-box sidecar.

Kill switch and the TUN mode need administrator rights.

## Build

See [BUILD.md](BUILD.md): `scripts/fetch_singbox.ps1` downloads the sidecar,
`cargo tauri build --bundles nsis` produces the installer. CI
(`.github/workflows/client-desktop.yml`) runs `node --test`, `cargo test`, and
builds the NSIS installer on `main`.

## Core tests

```sh
cd client && node --test
```

Nothing in this directory contacts a server, and no keys or links are stored
except the subscription URL kept in the UI's local storage.
