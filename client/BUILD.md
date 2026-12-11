# Сборка клиента Cyberdefency (Windows)

## Что делает приложение

- Системный режим (TUN, userspace `mixed`-стек — драйвер не нужен, но нужны
  права администратора) + запасной SOCKS на 127.0.0.1:1080.
- Geo-split: российские сайты напрямую, остальное через сервер.
- Kill-switch: брандмауэр Windows блокирует весь исходящий трафик, кроме
  sing-box (требуются права администратора; при выходе из приложения
  блокировка снимается).
- Автозапуск при входе в Windows (HKCU Run), трей с меню, закрытие в трей.
- Автообновление подписки (раз в 30 минут) и авто-фейловер при обрыве.
- Проверка внешнего IP из приложения.

## Требования

1. Rust stable. Для локальной сборки на Windows проще MSVC-тулчейн
   (Visual Studio Build Tools, компонент «Desktop development with C++»):
   ```powershell
   rustup default stable-x86_64-pc-windows-msvc
   ```
   GNU-тулчейн тоже работает (см. историю ниже), но требует MSYS2
   (`mingw-w64-ucrt-x86_64-gcc`) и пути **без кириллицы**.
2. WebView2 — уже есть на Windows 10/11.
3. Node.js для тестов ядра (`node --test` в `client/`).

## Sidecar sing-box

Скачать и положить в `src-tauri/binaries/` под именем с target-triple:

```powershell
cd client
powershell -File scripts/fetch_singbox.ps1 -OutDir src-tauri/binaries -Triple x86_64-pc-windows-msvc
```

Скрипт берёт последний релиз SagerNet/sing-box (windows-amd64) и переименовывает.
Каталог `binaries/` в git не хранится.

## Сборка

```powershell
cd client/src-tauri
cargo build                                  # debug: target\debug\vpn-client.exe
cargo tauri build --bundles nsis             # установщик: target\release\bundle\nsis\
```

Установщик NSIS кладёт sing-box рядом с приложением; `singbox_binary()` ищет его
в каталоге exe (`sing-box.exe` или `sing-box-x86_64-pc-windows-msvc.exe`).

## Проверки

```powershell
cd client && node --test                    # 50 тестов ядра
cd client/src-tauri && cargo test           # юнит-тесты shell
```

## Права администратора

TUN-режим и kill-switch требуют запуска от администратора. Если прав нет,
sing-box упадёт с понятной ошибкой, а kill-switch вернёт «Требуются права
администратора» — включите его после перезапуска приложения от админа
(установщик можно запустить с «Запуск от имени администратора»).

## Автообновление

Приложение проверяет `https://cyberdefency.com/releases/latest.json`
(файл в `site/public/releases/latest.json`). Когда там версия новее собранной —
предлагает скачать и установить обновление по полю `url`. Для выпуска релиза
обновите версию в `Cargo.toml` и `tauri.conf.json`, загрузите установщик и
пропишите его URL и `version` в манифесте.

## Подпись кода

Подпись выполняется в CI скриптом `scripts/sign.ps1`, если заданы секреты
`WINDOWS_CERT_PFX` (base64 PFX) и `WINDOWS_CERT_PASSWORD`. Без них шаг
пропускается.

- Для проверки механики подойдёт самоподписанный сертификат, но Windows
  SmartScreen всё равно покажет предупреждение.
- Для доверенной установки нужен сертификат подписи кода (OV/EV от
  публичного ЦС); PFX экспортируется с закрытым ключом и кладётся в секреты.

## История GNU-сборки (необязательно)

```powershell
rustup-init.exe -y --default-toolchain stable-x86_64-pc-windows-gnu --profile minimal
winget install MSYS2.MSYS2
C:\msys64\usr\bin\bash.exe -lc "pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-gcc"
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
```
