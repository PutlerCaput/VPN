# Сборка клиента (Windows, GNU-тулчейн)

Проверено на Windows 11, Rust 1.100.1, sing-box 1.14.6.

## Требования

1. **Rust (GNU toolchain)**:
   ```powershell
   rustup-init.exe -y --default-toolchain stable-x86_64-pc-windows-gnu --profile minimal
   ```
2. **gcc/ld (MSYS2)** — линкер для GNU-тулчейна:
   ```powershell
   winget install MSYS2.MSYS2
   C:\msys64\usr\bin\bash.exe -lc "pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-gcc"
   ```
   Затем добавить `C:\msys64\ucrt64\bin` в `PATH` при сборке.

3. **WebView2** — уже есть на Windows 10/11.

## Важные ограничения

- **Путь без кириллицы.** `ld` из GNU-тулчейна не находит файлы, если путь
  содержит не-ASCII (`Документы` и т.п.). Соберите из `C:\vpn-client`
  (копия `client/`), а не из каталога в `OneDrive\Документы`.
- **`icons/icon.ico` обязателен.** `tauri-build` падает без него на Windows.
  Минимальный ICO можно сгенерировать из PNG 32×32.

## Сборка

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
cd C:\vpn-client\src-tauri
cargo build          # debug: target\debug\vpn-client.exe
```

Готовый бинарник: `target/debug/vpn-client.exe` (~207 МБ в debug).

## Sidecar sing-box

Положить `sing-box.exe` (Windows amd64, релиз SagerNet) **рядом** с
`vpn-client.exe` — `singbox_binary()` ищет его в каталоге исполняемого файла,
иначе берёт из `PATH`.

Проверка конфига перед запуском:

```powershell
sing-box.exe check -c <config.json>
```

## Что передаёт UI

Кнопка «Подключиться» вызывает `start_vpn` с конфигом из
`buildSingboxClientConfig(link, { mux: true, ech: true })`:

- `multiplex: {enabled: true, protocol: "smux", padding: true}` — smux;
- `tls.ech: {enabled: true}` — ECH (PQ-обмен ключей включён в sing-box 1.13+);
- `route.rules` — гео-сплит: RU → direct, остальное → VPN.
