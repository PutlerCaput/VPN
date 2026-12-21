import { orderForFailover, parseSubscription } from "../core/subscription.mjs";
import { FailoverRunner } from "../core/failover.mjs";
import { buildSingboxClientConfig } from "../core/singbox.mjs";
import { rankByLatency } from "../core/ping.mjs";
import { runDiagnostics, formatDiagnostics } from "../core/diagnostics.mjs";

const $ = (id) => document.getElementById(id);
const status = $("status"), ipEl = $("ip"), list = $("list");
const connect = $("connect"), next = $("next"), log = $("log");

const tauri = window.__TAURI__;
const invoke = tauri?.core?.invoke;
const listen = tauri?.event?.listen;

let runner = null;
let vpnOn = false;
let refreshTimer = null;
let probeTimer = null;

const SUB_KEY = "cyberdefency-sub-url";
const FLAGS_KEY = "cyberdefency-flags";

function logLine(text) {
  log.style.display = "block";
  log.textContent = `[${new Date().toLocaleTimeString()}] ${text}\n` + log.textContent;
}
function setStatus(text, kind = "") { status.textContent = text; status.className = kind; }

function buildConfig(link) {
  return buildSingboxClientConfig(link, {
    mux: true,
    muxConnections: 4,
    muxStreams: 4,
    ech: true,
    geoSplit: $("geosplit").checked,
  });
}

async function connectFn(link) {
  if (invoke) {
    await invoke("start_vpn", { config: JSON.stringify(buildConfig(link)) });
  }
  return true;
}

function saveFlags() {
  localStorage.setItem(FLAGS_KEY, JSON.stringify({
    geo: $("geosplit").checked,
    ks: $("killswitch").checked,
    auto: $("autostart").checked,
    refresh: $("autorefresh").checked,
  }));
}
function restoreFlags() {
  try {
    const f = JSON.parse(localStorage.getItem(FLAGS_KEY) || "{}");
    $("geosplit").checked = f.geo ?? true;
    $("killswitch").checked = f.ks ?? false;
    $("autostart").checked = f.auto ?? false;
    $("autorefresh").checked = f.refresh ?? true;
  } catch { /* ignore */ }
}

async function refreshIp() {
  if (!invoke) { ipEl.textContent = "—"; return; }
  try {
    ipEl.textContent = await invoke("check_ip");
  } catch {
    ipEl.textContent = "—";
  }
}

function markActive() {
  const index = runner?.activeIndex ?? -1;
  [...list.children].forEach((li, i) => li.classList.toggle("active", i === index));
}

// No innerHTML: server-controlled names are rendered as text only.
function render(configs) {
  list.innerHTML = "";
  configs.forEach((config) => {
    const li = document.createElement("li");
    li.dataset.raw = config.raw;
    const box = document.createElement("div");
    const name = document.createElement("div");
    name.textContent = config.name || `${config.host}:${config.port}`;
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${config.host}:${config.port}`;
    box.append(name, meta);
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = config.core;
    li.append(box, badge);
    list.append(li);
  });
}

async function loadSubscription(url) {
  setStatus("Загрузка подписки…");
  try {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const configs = orderForFailover(parseSubscription(await response.text()));
    if (configs.length === 0) throw new Error("в подписке нет конфигураций");
    render(configs);
    runner = new FailoverRunner(configs, connectFn, {
      onEvent: (event) => {
        if (event.type === "connected") {
          markActive();
          setStatus(`Подключено: ${event.config.core}`, "ok");
          refreshIp();
        } else if (event.type === "failed" || event.type === "error") {
          setStatus(`Не удалось через ${event.config?.core}, пробуем следующий…`);
        }
      },
    });
    connect.disabled = false;
    next.disabled = true;
    $("fastest").disabled = false;
    setStatus(`Загружено конфигураций: ${configs.length}`);
  } catch (error) {
    setStatus(`Ошибка подписки: ${error.message}`, "err");
  }
}

async function applyKillSwitch() {
  if (!$("killswitch").checked || !vpnOn) return;
  try {
    if (invoke) await invoke("set_kill_switch", { enable: true });
  } catch (e) {
    setStatus("Kill-switch не включён: " + e, "err");
  }
}

function startProbe() {
  stopProbe();
  probeTimer = setInterval(async () => {
    if (!vpnOn || !runner) return;
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 5000);
      await fetch("https://api.ipify.org?format=json", { signal: controller.signal, cache: "no-store" });
      clearTimeout(timeout);
    } catch {
      logLine("проверка не прошла — переключаю транспорт");
      await failover();
    }
  }, 15000);
}
function stopProbe() { if (probeTimer) { clearInterval(probeTimer); probeTimer = null; } }

function startRefresh() {
  stopRefresh();
  refreshTimer = setInterval(async () => {
    const url = $("sub").value.trim();
    if (!url || !runner) return;
    try {
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) return;
      const configs = orderForFailover(parseSubscription(await response.text()));
      const same = JSON.stringify(configs.map((c) => c.raw)) ===
        JSON.stringify(runner.configs.map((c) => c.raw));
      if (same) return;
      logLine("подписка изменилась — обновляю");
      render(configs);
      runner = new FailoverRunner(configs, connectFn, runner.onEvent);
      connect.disabled = false;
      if (vpnOn) {
        await runner.connect();
        markActive();
        await applyKillSwitch();
      }
    } catch (error) {
      logLine("обновление подписки не удалось: " + error.message);
    }
  }, 30 * 60 * 1000);
}
function stopRefresh() { if (refreshTimer) { clearInterval(refreshTimer); refreshTimer = null; } }

async function failover() {
  if (!runner) return;
  const chosen = await runner.switchToNext();
  if (chosen) {
    markActive();
    setStatus(`Переключено: ${chosen.core}`, "ok");
    refreshIp();
  } else {
    await tryDnsFallback();
  }
}

// Last-resort channel: when every primary transport is blocked but plain DNS
// still resolves, probe the TCP-over-DNS tunnel via the Rust `dns_tunnel`
// command. A single-shot relay (not a full SOCKS proxy), so it confirms the
// channel is alive rather than replacing the VPN wholesale.
async function tryDnsFallback() {
  if (!invoke) {
    setStatus("Все транспорты недоступны.", "err");
    return;
  }
  setStatus("Проверяю аварийный канал через DNS…", "warn");
  try {
    const reply = await invoke("dns_tunnel", {
      domain: "tun.cyberdefency.com",
      dnsServer: "1.1.1.1",
      host: "example.com",
      port: 80,
      data: "GET / HTTP/1.0\r\nHost: example.com\r\n\r\n",
    });
    if (reply && /HTTP\/\d|200 OK|301|302/.test(reply)) {
      setStatus("Аварийный канал через DNS работает.", "ok");
      logLine("DNS-туннель: ответ от example.com получен");
    } else {
      setStatus("Все транспорты недоступны, DNS-канал пуст.", "err");
    }
  } catch (e) {
    logLine("DNS-туннель недоступен: " + e);
    setStatus("Все транспорты и DNS-канал недоступны.", "err");
  }
}

async function turnOn() {
  if (!runner) return;
  setStatus("Подключение…");
  const chosen = await runner.connect();
  if (!chosen) {
    await tryDnsFallback();
    return;
  }
  vpnOn = true;
  connect.textContent = "Отключиться";
  connect.classList.add("on");
  connect.disabled = false;
  next.disabled = false;
  $("checkip").disabled = false;
  markActive();
  setStatus(`Подключено: ${chosen.core}`, "ok");
  await refreshIp();
  await applyKillSwitch();
  startProbe();
}

async function turnOff() {
  if (invoke) await invoke("stop_vpn");
  vpnOn = false;
  connect.textContent = "Подключиться";
  connect.classList.remove("on");
  connect.disabled = !runner;
  next.disabled = true;
  $("checkip").disabled = true;
  setStatus(runner ? "Отключено" : "Загрузите подписку");
  ipEl.textContent = "—";
  stopProbe();
}

async function boot() {
  restoreFlags();
  const saved = localStorage.getItem(SUB_KEY);
  if (saved) {
    $("sub").value = saved;
    await loadSubscription(saved);
  }
  if (invoke) {
    try {
      $("autostart").checked = await invoke("autostart_status");
    } catch { /* ignore */ }
    try {
      const alive = await invoke("vpn_status");
      if (alive && runner) {
        vpnOn = true;
        connect.textContent = "Отключиться";
        connect.classList.add("on");
        connect.disabled = false;
        next.disabled = false;
        $("checkip").disabled = false;
        refreshIp();
        startProbe();
      }
    } catch { /* ignore */ }
  }
  if ($("autorefresh").checked) startRefresh();
}

$("load").addEventListener("click", async () => {
  const url = $("sub").value.trim();
  if (!url) return setStatus("Укажите ссылку подписки.", "err");
  localStorage.setItem(SUB_KEY, url);
  await loadSubscription(url);
});

connect.addEventListener("click", async () => {
  if (!runner) return;
  try {
    vpnOn ? await turnOff() : await turnOn();
  } catch (e) {
    setStatus("Не удалось: " + e, "err");
  }
});

next.addEventListener("click", failover);
$("checkip").addEventListener("click", refreshIp);

$("diagnose").addEventListener("click", async () => {
  setStatus("Диагностика сети…");
  try {
    const sub = $("sub").value.trim();
    const report = await runDiagnostics({ subscriptionUrl: sub || undefined });
    log.style.display = "block";
    log.textContent = "Диагностика:\n" + formatDiagnostics(report) + "\n\n" + log.textContent;
    const ok = report.every((c) => c.ok);
    setStatus(ok ? "Диагностика: всё в порядке." : "Диагностика: есть сбои — смотрите лог.", ok ? "ok" : "err");
  } catch (e) {
    setStatus("Диагностика: " + e, "err");
  }
});

$("fastest").addEventListener("click", async () => {
  if (!runner) return;
  setStatus("Измеряю задержку серверов…");
  try {
    const ordered = await rankByLatency(runner.configs);
    if (ordered.length === 0) return setStatus("Нет конфигураций.", "err");
    runner = new FailoverRunner(ordered, connectFn, runner.onEvent);
    render(ordered);
    connect.disabled = false;
    markActive();
    if (vpnOn) {
      const chosen = await runner.connect();
      if (!chosen) return setStatus("Быстрый сервер не поднялся.", "err");
      markActive();
      setStatus(`Быстрый сервер: ${chosen.core}`, "ok");
      refreshIp();
    } else {
      setStatus(`Быстрый сервер: ${ordered[0].core}`, "ok");
    }
  } catch (e) {
    setStatus("Измерение задержки: " + e, "err");
  }
});

$("about").addEventListener("click", async () => {
  if (invoke) {
    try { $("about-version").textContent = await invoke("app_version"); } catch { /* ignore */ }
  } else {
    $("about-version").textContent = "web";
  }
  $("about-modal").hidden = false;
});
$("about-close").addEventListener("click", () => {
  $("about-modal").hidden = true;
});

$("update").addEventListener("click", async () => {
  if (!invoke) return setStatus("Обновления доступны только в приложении.");
  setStatus("Проверка обновлений…");
  try {
    const info = await invoke("check_update");
    if (!info.available) {
      setStatus("Установлена актуальная версия.", "ok");
      return;
    }
    const ok = confirm(`Доступна версия ${info.version}. Установить сейчас?`);
    if (!ok) return setStatus(`Доступна версия ${info.version}.`, "ok");
    setStatus(`Скачивание версии ${info.version}…`);
    await invoke("download_update", { url: info.url });
    setStatus("Проверка установщика…");
    await invoke("install_update", { expectedSha256: info.sha256 });
    setStatus("Установка обновления…");
  } catch (e) {
    setStatus("Обновление: " + e, "err");
  }
});

for (const id of ["geosplit", "killswitch", "autostart", "autorefresh"]) {
  $(id).addEventListener("change", async () => {
    saveFlags();
    if (id === "killswitch") {
      try {
        if (invoke) await invoke("set_kill_switch", { enable: $("killswitch").checked });
      } catch (e) {
        $("killswitch").checked = false;
        setStatus("Kill-switch: " + e, "err");
      }
    } else if (id === "autostart") {
      try {
        if (invoke) await invoke("set_autostart", { enable: $("autostart").checked });
      } catch (e) {
        $("autostart").checked = false;
        setStatus("Автозапуск: " + e, "err");
      }
    } else if (id === "autorefresh") {
      $("autorefresh").checked ? startRefresh() : stopRefresh();
    } else if (id === "geosplit" && vpnOn && runner?.current) {
      await connectFn(runner.current);
      setStatus("Настройки применены; соединение перезапущено.", "ok");
    }
  });
}

if (listen) {
  listen("sidecar-exited", async () => {
    logLine("sidecar завершился");
    if (vpnOn) {
      vpnOn = false;
      setStatus("Соединение прервано — переподключаюсь…");
      await failover();
      if (runner?.current) {
        vpnOn = true;
        setStatus(`Переподключено: ${runner.current.core}`, "ok");
      }
    }
  });
}

boot();
