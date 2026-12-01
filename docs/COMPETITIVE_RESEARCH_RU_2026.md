# Конкурентный анализ: работающие VPN для РФ (декабрь 2026)

Источники: [awesome-vpn-russia-2026](https://github.com/evilork/awesome-vpn-russia-2026),
[awesome-vpn-list-russia](https://github.com/kozlovartem20201/awesome-vpn-list-russia),
[vpn-status.site](https://vpn-status.site), [AmneziaVPN](https://github.com/amnezia-vpn/amnezia-client).

## Что работает в РФ (2026)

| Протокол | Статус | Примечание |
|---|---|---|
| VLESS + Reality | ✅ стабильно | «золотой стандарт» |
| VLESS + Vision | ✅ стабильно | надёжный fallback |
| Trojan | ✅ стабильно | маскируется под HTTPS |
| AmneziaWG | ✅ стабильно | WireGuard + обфускация |
| Hysteria2 (QUIC) | ✅ стабильно | высокая скорость |
| Shadowsocks 2022 | ⚠️ частично | детектится у части провайдеров |
| WireGuard (vanilla) | ❌ блокируется | по UDP-сигнатуре |
| OpenVPN / IKEv2 / L2TP | ❌ блокируется | повсеместно |

Вывод: работают только протоколы с маскировкой. Наш `deploy/transports/` уже
покрывает 4 из 5 рабочих (Reality, Vision, Trojan+WS, Hysteria2), а `deploy/awg/`
— AmneziaWG с рандомизацией `jc/jmin/jmax/s1/s2/h1-h4`.

## Что делают лидеры и что из этого стоит взять

| Сервис | Что у них | У нас | Берём |
|---|---|---|---|
| Orden VPN | VLESS-Reality + Hysteria2 с автопереключением, клиент на sing-box (MIT) | failover есть (`services/failover/`, `client/core`) | ✅ уже есть |
| Connecta / EasyVPN | VLESS+Reality, оплата МИР/СБП, Happ/INCY, режим «белых списков» | Reality + YooKassa/СБП + подписки | ✅ уже есть |
| AmneziaVPN | AmneziaWG с обфускацией; клиент C++ (Cloak, Shadowsocks, IKEv2) | AWG-параметры есть; Cloak нет | **Cloak как транспорт** |
| BlancVPN | Outline/Shadowsocks, безлимит устройств, сервер в РФ | — | сервер в РФ (не приоритет) |
| hidemy.name | «Хамелеон» (обфускация OpenVPN) | — | устаревшая база |
| LibraVPN / Windscribe | split tunneling, kill switch, Android TV | нет | **split tunneling, kill switch** |
| Lantern / Psiphon | P2P-сеть, ротация IP | — | вне области (серверная сеть) |
| PaperVPN / The Ins | гарантия возврата, рефералы | trial есть | реферальная программа, возврат |

## Семь целевых сервисов — детально

| Сервис | Протоколы / механика | Что ценного | Что берём |
|---|---|---|---|
| **Amnezia VPN** | AmneziaWG (WG + обфускация), VLESS Reality, self-hosted, аудиты 7ASecurity | «свой сервер за минуты» | уже есть (AWG + Reality) |
| **Red Shield VPN** | RedLink (маскировка в случайные UDP), RedLink TLS / TLS Plus (VLESS + TLS) | UDP-обфускация + TLS-маскировка | уже есть (Hysteria2 + Reality) |
| **BlancVPN** | Outline (Shadowsocks), V2Ray, WireGuard, OpenVPN; 50+ локаций; сервер в РФ | мультипротокол + RU-выход | мультипротокол есть; RU-выход — продуктовое |
| **Ural VPN** | тарифы под задачи (YouTube/стриминг, RU-сайты из-за рубежа) | сегментация тарифов | биллинг-идея |
| **LibraVPN** | split tunneling, Android TV, роутеры, 8 серверов, аудит | клиентский охват | split tunneling есть; TV/роутеры — вне Tauri |
| **Vepen.online** | «умный VPN», 36 стран, 10 устройств, 300 Мбит/с | автовыбор сервера | failover есть |
| **Outline VPN (Jigsaw)** | Shadowsocks + access keys `ss://`, Outline Manager, аудиты Cure53 | выдача ключом без панели | **генерация `ss://`-ключей** |

Вывод: по протоколам и клиентским фичам мы уже не уступаем всем семи. Единственное
недостающее в коде — **формат ключа Outline (`ss://`, SIP002)**: он даёт выдачу
доступа одним ключом, совместимым с Outline-клиентом и любым Shadowsocks-клиентом,
без привязки к панели. Реализовано в `deploy/transports/generate.py: ss_link()`.

## Приоритеты внедрения

1. **Split tunneling** — клиентское ядро (`client/core/split-tunnel.mjs`), список
   доменов/приложений, которые идут мимо VPN (банки, Госуслуги).
2. **Kill switch** — флаг в клиенте: при обрыве туннеля блокировать трафик.
3. **Cloak** — плагируемый транспорт: маскирует прокси под легитимный HTTPS
   (`cbeuw/Cloak`), полезен там, где Reality не проходит (жёсткие белые списки).
4. **Режим «белых списков»** — отдельный профиль: VLESS+Reality только на 443
   с SNI популярного сайта (уже есть, нужно явно назвать в подписке).
5. **Реферальная программа и возврат** — биллинг-фичи (вне текущего этапа).

## Что не копируем

- Собственные проприетарные протоколы (StarGuard, «Хамелеон») — закрытые и
  устаревшие по базе (OpenVPN).
- P2P-сети (Lantern/Psiphon) — отдельная инфраструктура, не наш масштаб.
- Сторонние клиенты с закрытым кодом — используем sing-box/Tauri.
