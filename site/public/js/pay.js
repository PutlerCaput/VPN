(function () {
  var API = "/api/v1";
  var tokens = null;
  try {
    tokens = JSON.parse(localStorage.getItem("cd-pay-tokens") || "null");
  } catch (e) {
    tokens = null;
  }

  function $(id) {
    return document.getElementById(id);
  }

  function saveTokens(pair) {
    tokens = pair;
    localStorage.setItem("cd-pay-tokens", JSON.stringify(pair));
  }

  function setText(id, text) {
    $(id).textContent = text;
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
    try {
      data = await response.json();
    } catch (e) {
      data = null;
    }
    if (!response.ok) {
      throw new Error((data && data.error) || "Ошибка " + response.status);
    }
    return data;
  }

  function showSection(id, show) {
    var element = $(id);
    if (element) element.hidden = !show;
  }

  function addLink(parent, href, text) {
    var a = document.createElement("a");
    a.href = href;
    a.textContent = text;
    a.target = "_blank";
    a.rel = "noopener";
    parent.append(a);
  }

  async function loadAccount() {
    var me = await api("/me");
    var text = "Вы вошли как " + (me.email || me.username || "пользователь");
    if (me.status === "active" && me.expires_at) {
      text += " · подписка активна до " + new Date(me.expires_at * 1000).toLocaleDateString("ru-RU");
    } else {
      text += " · подписка не активна";
    }
    setText("account-info", text);
    showSection("account-block", true);
    if (me.status === "active") {
      showConfig();
    } else {
      showSection("config-block", false);
    }
    if (!me.offer_accepted) {
      showSection("offer-block", true);
      showSection("pay-block", false);
    } else {
      showSection("offer-block", false);
      showSection("pay-block", true);
      await loadTariffs();
    }
  }

  async function showConfig() {
    try {
      var config = await api("/config");
      if (!config || !config.config_link) return;
      $("config-link").value = config.config_link;
      showSection("config-row", true);
      showSection("config-block", true);
      setText("config-note", "Подписка активна. Вставьте эту ссылку в приложение (или отсканируйте QR в приложении):");
    } catch (e) {
      showSection("config-block", false);
    }
  }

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

  async function loadTariffs() {
    var data = await api("/tariffs");
    var tiers = data.tiers || [];
    var tierSelect = $("tier");
    while (tierSelect.firstChild) tierSelect.removeChild(tierSelect.firstChild);
    tiers.forEach(function (tier) {
      var option = document.createElement("option");
      option.value = tier.key;
      option.textContent = tier.title;
      tierSelect.append(option);
    });
    renderPrices(tiers);
  }

  function currentPrices() {
    return window.__cdTiers || [];
  }

  function renderPrices(tiers) {
    window.__cdTiers = tiers;
    var key = $("tier").value;
    var tier = tiers.filter(function (t) { return t.key === key; })[0];
    var monthsSelect = $("months");
    while (monthsSelect.firstChild) monthsSelect.removeChild(monthsSelect.firstChild);
    if (!tier) return;
    tier.prices.forEach(function (price) {
      var option = document.createElement("option");
      option.value = String(price.months);
      option.textContent = price.months + " мес.";
      monthsSelect.append(option);
    });
    updatePrice();
  }

  function updatePrice() {
    var tiers = currentPrices();
    var key = $("tier").value;
    var tier = tiers.filter(function (t) { return t.key === key; })[0];
    if (!tier) return;
    var price = tier.prices.filter(function (p) { return String(p.months) === $("months").value; })[0];
    if (!price) return;
    var method = $("method").value;
    if (method === "usdt") {
      setText("price-line", "К оплате: " + price.usdt + " USDT");
    } else {
      setText("price-line", "К оплате: " + price.rub + " ₽");
    }
  }

  $("request-code").addEventListener("click", async function () {
    var email = $("email").value.trim();
    if (!email) return;
    setText("login-status", "Отправляю код…");
    try {
      var result = await api("/auth/email/request", {
        method: "POST",
        body: JSON.stringify({ email: email }),
      });
      if (result && result.sent) {
        showSection("code-row", true);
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
      showSection("login-block", false);
      await loadAccount();
    } catch (e) {
      setText("login-status", "Ошибка входа: " + e.message);
    }
  });

  $("accept-offer").addEventListener("click", async function () {
    try {
      await api("/legal/accept", { method: "POST", body: "{}" });
      await loadAccount();
    } catch (e) {
      setText("account-info", "Ошибка: " + e.message);
    }
  });

  $("tier").addEventListener("change", function () {
    renderPrices(currentPrices());
  });
  $("months").addEventListener("change", updatePrice);
  $("method").addEventListener("change", updatePrice);

  $("pay").addEventListener("click", async function () {
    var method = $("method").value;
    var body = {
      tier: $("tier").value,
      months: Number($("months").value),
      method: method,
      email: $("email").value.trim(),
      return_url: window.location.origin + "/pay/?paid=1",
    };
    setText("pay-status", "Создаю платёж…");
    try {
      var payment = await api("/payments/create", {
        method: "POST",
        body: JSON.stringify(body),
      });
      var box = $("payment-body");
      while (box.firstChild) box.removeChild(box.firstChild);
      if (method === "usdt") {
        var line = document.createElement("p");
        line.textContent = "К оплате: " + payment.amount_usdt + " USDT";
        box.append(line);
        var p = document.createElement("p");
        addLink(p, payment.pay_url, "Перейти к оплате USDT");
        box.append(p);
      } else {
        var line2 = document.createElement("p");
        line2.textContent = "К оплате: " + payment.amount_rub + " ₽";
        box.append(line2);
        var p2 = document.createElement("p");
        addLink(p2, payment.payment_url, "Перейти к оплате через СБП");
        box.append(p2);
        if (payment.qr_url) {
          var qr = document.createElement("img");
          qr.src = payment.qr_url;
          qr.alt = "QR для оплаты";
          qr.style.maxWidth = "240px";
          box.append(qr);
        }
        if (payment.manual) {
          var note = document.createElement("p");
          note.textContent = "Платёж обрабатывается вручную: следуйте инструкции на странице оплаты.";
          box.append(note);
        }
      }
      showSection("payment-result", true);
      setText("pay-status", "После оплаты нажмите «Проверить оплату».");
    } catch (e) {
      setText("pay-status", "Ошибка: " + e.message);
    }
  });

  $("check-payment").addEventListener("click", checkPayment);

  async function checkPayment() {
    setText("pay-status", "Проверяю оплату…");
    try {
      await loadAccount();
      var me = await api("/me");
      if (me.status === "active") {
        setText("pay-status", "Оплата получена — подписка активна.");
      } else {
        setText("pay-status", "Оплата пока не подтверждена. Обновите через минуту.");
      }
    } catch (e) {
      setText("pay-status", "Ошибка: " + e.message);
    }
  }

  if (tokens) {
    loadAccount()
      .then(function () {
        if (new URLSearchParams(window.location.search).has("paid")) {
          return checkPayment();
        }
      })
      .catch(function () {
        tokens = null;
        localStorage.removeItem("cd-pay-tokens");
      });
  }
})();
