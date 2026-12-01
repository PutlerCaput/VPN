# Техники «неуязвимого» VPN — статус внедрения

Сводка по десяти уровням защиты и их состоянию в проекте (декабрь 2026).

| # | Техника | Реализация у нас | Статус |
|---|---|---|---|
| 1 | Многоуровневая обфускация (заголовки, размеры, тайминги, padding) | AmneziaWG: рандомизация `jc/jmin/jmax/s1/s2/h1-h4` в `deploy/awg/agent.py` | ✅ есть |
| 2 | Маскировка под легитимный HTTPS | VLESS+Reality (TLS-рукопожатие реального сайта) в `deploy/transports/` | ✅ есть |
| 3 | Адаптивная смена стратегий «на лету» | `services/failover/` (EWMA+IsolationForest детектор, ротатор) + `FailoverRunner` в клиенте | ✅ есть |
| 4 | Динамические/рандомизированные сигнатуры | uTLS-отпечатки (`chrome/firefox/safari/edge/random`) в генераторе и клиенте | ✅ есть |
| 5 | Маскировка под разные протоколы (QUIC/DNS/локальные сервисы) | Hysteria2 (QUIC), Trojan-WS (HTTPS), Cloak (HTTPS-мимикрия); whitelist-cover (gosuslugi/sberbank/vk) | ✅ есть |
| 6 | Устойчивость к активному прощупыванию | Reality (не отвечает без ключа), Cloak (редирект на реальный сайт) | ✅ есть |
| 7 | Сокрытие SNI (ECH) | `ech` с постквантовыми схемами подписи в клиентском конфиге (`client/core/singbox.mjs`, опция `ech`) | ✅ добавлено (PR после #84) |
| 8 | Устойчивость к «белым спискам» | `whitelist: true` в инвентаре (cover из белого списка ТСПУ) + relay-цепочки `deploy/layered` | ✅ есть |
| 9 | Постквантовая криптография (ML-KEM) | включена через `pq_signature_schemes_enabled` в ECH; cloudflared уже использует X25519MLKEM768 | ✅ добавлено (PR после #84) |
| 10 | Мультиплексирование (smux) | `mux: smux` с padding в клиентских outbounds (`singbox.mjs`, опция `mux`); Hysteria2 — нативный mux | ✅ добавлено (PR после #84) |

Вывод: все десять техник покрыты. Последние три (ECH, PQ-подписи, smux)
реализованы опциями клиентского конфига: `buildSingboxClientConfig(link,
{ mux: true, ech: true })`. Реальная проверка ECH/PQ требует сборки Tauri с
актуальным sing-box.
