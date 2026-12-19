// Trial onboarding: email login -> accept offer -> show config link with
// OS-detected single recommended client and a deep-link to open it.
(function () {
  var API = "/api/v1";
  var tokens = null;
  try {
    tokens = JSON.parse(localStorage.getItem("cd-pay-tokens") || "null");
  } catch (e) {
    tokens = null;
  }

  function $(id) { return document.getElementById(id); }
  function setText(id, text) { $(id).textContent = text; }
  function show(id, on) { var el = $(id); if (el) el.hidden = !on; }
  function saveTokens(pair) {
    tokens = pair;
    localStorage.setItem("cd-pay-tokens", JSON.stringify(pair));
  }

  async function raw(path, init) {
    var headers = Object.assign({}, (init && init.headers) || {});
    if (init && init.body) headers["Content-Type"] = "application/json";
    if (tokens && tokens.access_token) headers["Authorization"] = "Bearer " + tokens.access_token;
    return fetch(API + path, Object.assign({}, init || {}, { headers: headers }));
  }

  async function api(path, init) {
    var response = await raw(path, init);
    if (response.status === 401 && tokens && tokens.refresh_token) {
      var refresh = await fetch(API + "/auth/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: tokens.refresh_token }),
      });
      if (refresh.ok) {
        saveTokens(await refresh.json());
        response = await raw(path, init);
      } else {
        tokens = null;
        localStorage.removeItem("cd-pay-tokens");
        throw new Error("unauthorized");
      }
    }
    var data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok) throw new Error((data && data.error) || ("Ошибка " + response.status));
    return data;
  }

  function detectOS() {
    var ua = navigator.userAgent;
    if (/iPhone|iPad|iPod/i.test(ua)) return "ios";
    if (/Android/i.test(ua)) return "android";
    if (/Macintosh/i.test(ua)) return "macos";
    return "windows";
  }

  var APPS = {
    ios: { name: "Streisand", url: "https://apps.apple.com/app/streisand/id6450534064" },
    android: { name: "v2rayNG", url: "https://play.google.com/store/apps/details?id=com.v2ray.ang" },
    macos: { name: "Hiddify", url: "https://github.com/hiddify/hiddify-app/releases" },
    windows: { name: "Hiddify", url: "https://github.com/hiddify/hiddify-app/releases" },
  };

  function revealApp() {
    var os = detectOS();
    var app = APPS[os];
    $("app-reco").textContent = "Мы определили вашу систему. Установите " + app.name + " — бесплатно.";
    $("app-link").href = app.url;
    show("step-app", true);
  }

  async function loadConfig() {
    try {
      await api("/legal/accept", { method: "POST", body: "{}" });
    } catch (e) {
      // Offer may already be accepted; the config call below is what matters.
    }
    var config = await api("/config");
    if (config && config.config_link) {
      $("config-link").value = config.config_link;
      $("deep-link").href = config.config_link;
      show("step-import", true);
    }
  }

  $("request-code").addEventListener("click", async function () {
    var email = $("email").value.trim();
    if (!email) return;
    setText("login-status", "Отправляю код…");
    try {
      var result = await api("/auth/email/request", { method: "POST", body: JSON.stringify({ email: email }) });
      if (result && result.sent) {
        show("code-row", true);
        setText("login-status", "Код отправлен на почту. Введите его ниже.");
      } else {
        setText("login-status", "Не удалось отправить код. Проверьте адрес.");
      }
    } catch (e) {
      setText("login-status", "Ошибка: " + e.message);
    }
  });

  $("verify-code").addEventListener("click", async function () {
    var email = $("email").value.trim();
    var code = $("code").value.trim();
    if (!code) return;
    setText("login-status", "Проверяю код…");
    try {
      saveTokens(await api("/auth/email/verify", {
        method: "POST",
        body: JSON.stringify({ email: email, code: code }),
      }));
      setText("login-status", "Вход выполнен.");
      show("step-email", false);
      revealApp();
      await loadConfig();
    } catch (e) {
      setText("login-status", "Ошибка входа: " + e.message);
    }
  });

  $("copy-config").addEventListener("click", async function () {
    var field = $("config-link");
    field.select();
    try {
      await navigator.clipboard.writeText(field.value);
      setText("copy-status", "Ссылка скопирована.");
    } catch (e) {
      setText("copy-status", "Скопируйте ссылку вручную (Ctrl+C).");
    }
  });

  if (tokens) {
    revealApp();
    loadConfig().catch(function () {
      tokens = null;
      localStorage.removeItem("cd-pay-tokens");
    });
  }
})();
