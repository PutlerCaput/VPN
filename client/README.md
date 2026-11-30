# Client — lightweight cross-platform VPN client

A minimalist client in three layers:

| Layer | Path | Needs | Purpose |
|---|---|---|---|
| Core | `core/*.mjs` | nothing | subscription parsing + failover ordering |
| UI | `ui/index.html` | nothing | один экран: подписка → подключение |
| Shell | `src-tauri/` | Rust + Tauri 2 | нативное окно + sidecar `sing-box` |

The core and the UI are dependency-free ES modules, so they run unchanged in
Node (tests) and in the Tauri webview. Rust is only needed for the packaged
binary.

## Core

```js
import { orderForFailover, parseSubscription } from "./core/subscription.mjs";
import { FailoverRunner } from "./core/failover.mjs";

const configs = orderForFailover(parseSubscription(await (await fetch(subUrl)).text()));
const runner = new FailoverRunner(configs, (config) =>
  window.__TAURI__.core.invoke("connect", { config: JSON.stringify(config) }),
);
await runner.connect();      // REALITY → Trojan-WS → Hysteria2
await runner.switchToNext(); // on detected blocking
```

`parseSubscription` accepts base64-encoded share links, plain newline links, or
a sing-box JSON config. `orderForFailover` puts REALITY first, then Trojan-WS,
then Hysteria2, with an optional `preferredHost` to pin an endpoint.

## Tests

```sh
cd client && node --test
```

14 tests, no install: link parsing, base64/JSON subscriptions, failover order,
and runner behaviour (walk, skip-active, all-fail, thrown errors).

## Build (requires Rust)

```sh
cargo install tauri-cli
cd client/src-tauri && cargo tauri build
```

Ship the `sing-box` binary next to the app (or on `PATH`); the shell's `connect`
command writes the JSON config and runs `sing-box run -c`. Wire the failover
engine's `AnomalyEvent` to `runner.switchToNext()` from the UI when a probe
reports blocking.

Nothing in this directory contacts a server, and no keys or links are stored.
