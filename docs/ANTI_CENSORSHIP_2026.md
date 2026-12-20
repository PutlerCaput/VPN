# Блокировки VPN в 2026: разбор и состояние проекта

Редакция: декабрь 2026. Сводка по публичным источникам (TSPU research 2026,
issue-трекеры sing-box / Xray / zapret / GoodbyeDPI, TiredVPN, DPI-SwitchBack) и
сопоставление с текущим проектом Cyberdefency.

## Ключевые тренды 2026

| Техника блокировки | Что делает ТСПУ | Контрмеры |
|---|---|---|
| Портовая фильтрация QUIC/UDP | Режет QUIC вне 443; нестандартные порты ненадёжны | Держать UDP-транспорт на 443; QUICv2 предпочтителен |
| Июньская волна 2026 | XHTTP+Reality одномоментно просел (класс S2*); реассеблировка пакетов сделала одиночную сегментацию бесполезной | Диверсификация транспортов; не полагаться на один |
| Поведенческий скоринг ClientHello | Оценка ClientHello/SNI по статистике | uTLS-ротация fingerprint'ов + реалистичные SNI |
| Белые списки (моб. операторы) | Пропускают только «разрешённые» домены | Маскировка SNI под RU-white-list домены (Госуслуги/банки/маркетплейсы) |
| Реассеблировка | Склейка фрагментов до анализа | MSS clamp + корректный MTU (уже есть) |

## Что уже покрыто в проекте

- **REALITY + uTLS-ротация** (`deploy/transports/generate.py`: `chrome/firefox/safari/edge/random`) — контрмера к скорингу ClientHello.
- **Trojan+WS (8443) и Trojan+XHTTP (8444)** — CDN-fallback при блокировке TCP.
- **Hysteria2 на UDP 443** — out-of-band канал; `alpn h3`, obfs salamander (клиент: `singbox.mjs`).
- **Mux (smux 4×4)** — против per-connection throttling.
- **Geo-split RU напрямую** — снимает нагрузку, банки не ломаются.
- **FailoverRunner + rankByLatency** — адаптивный выбор транспорта (как TiredVPN).
- **SNI-хантер** (`deploy/site/sni_hunter.py`) — автообновление живых covers.
- **MSS clamp + BBR** на сервере — против фрагментации/шейпинга.

## Что добавить (roadmap, по убыванию)

1. **DNS-туннелирование (DoH/DoT)** — запасной канал при полной блокировке TCP+UDP
   (подход vaydns). **Прототип добавлен**: `deploy/dnstunnel/dnstunnel.py`
   (TCP-over-DNS через делегированный поддомен; требуется NS-запись вида
   `tun.cyberdefency.com NS <server-ip>` и порт 53/UDP на сервере). Полный
   мультиплексированный релей — следующий шаг.
2. **QUICv2 для Hysteria2** — **покрыто свежими ядрами**: клиентский sing-box
   качается `releases/latest` (`client/scripts/fetch_singbox.ps1`), сервер —
   hiddify-core 5.5.5 / sing-box 1.15 (quic-go v1+v2, Version Negotiation
   включает QUICv2 автоматически; Hysteria2 «parrots Chrome's QUIC handshake»).
3. **Регулярный прогон SNI-хантера** с РФ-входа (кроном каждые 10–15 мин) — при
   появлении РФ-релея.
4. **Оценка поведения соединений** на сервере (детект аномалий handshake) — уже
   частично есть (`services/failover/detector.py`).

## Что изменено в этой редакции

- Расширен `WHITELIST_COVERS` в `deploy/transports/generate.py` доменами Ozon,
  Wildberries, mos.ru, CDN Тинькофф — больше «разрешённых» covers для маскировки
  под белые списки мобильных операторов.
