---
layout: ../../layouts/Layout.astro
title: "Скачать Cyberdefency для Windows"
description: "Скачать приложение Cyberdefency для Windows 10/11: установщик со встроенным ядром, российские сайты напрямую, обновления по SHA-256."
---

# Скачать

- [Windows](/download/) — установщик x64 (21 МБ).
- [Android](/download/android/) — APK со встроенным ядром (~26 МБ).

---

# Скачать для Windows

**Cyberdefency 0.2.0** — приложение для Windows 10/11 (x64).

<a class="nav-cta" href="/download/cyberdefency-setup.exe">⬇ Скачать установщик (21 МБ)</a>

## Что внутри

- Защищённое соединение в публичных сетях: шифрование на участке
  «устройство — сервер».
- Российские сайты (банки, Госуслуги, маркетплейсы) — напрямую, быстро и
  без ошибок, связанных с зарубежным адресом.
- Системный режим для всего трафика приложения, переключение транспортов
  при блокировках, проверка IP в один клик.
- Автопродление подписки, пробный период 24 часа, тариф от 299 ₽ за 30 дней.

## Требования

- Windows 10/11, архитектура x64;
- для системного режима и kill-switch нужен запуск от имени администратора.

## Проверка файла

**Версия:** <span id="dl-version">…</span>
**SHA-256 установщика:** <code id="dl-sha">…</code>

<small>Значения подставляются из манифеста обновлений.</small>

Приложение проверяет хеш автоматически при обновлении. Проверить вручную
(Windows PowerShell):

```powershell
Get-FileHash .\cyberdefency-setup.exe -Algorithm SHA256
```

## Как начать

1. Установите и запустите приложение.
2. Вставьте ссылку-подписку (она есть в боте) и нажмите «Загрузить».
3. Нажмите «Подключиться».

- [Как настроить](/docs/setup/)
- [Тарифы](/pricing/)
- [Пробный период](/trial/)

<script>
  fetch("/releases/latest.json", { cache: "no-store" })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      document.getElementById("dl-version").textContent = d.version;
      document.getElementById("dl-sha").textContent = d.sha256;
    })
    .catch(function () {});
</script>
