# Многоуровневая схема: XHTTP + REALITY, резерв через RU, аварийный WebRTC

Состояние: **план и готовые конфиги, на серверах ничего не менялось.** Комплект
`deploy/layered/` собран и проверен на Xray 26.11.9 (та же версия, что закреплена
в CI для четырёх узлов): `xray run -test` принимает обе серверные конфигурации,
локальный сквозной прогон через собранный комплект отдаёт HTTP 200 по слоям 0 и 1
(XHTTP + REALITY и raw + REALITY + Vision). Проверка на реальных VPS, в сетях
операторов и на клиентах — за владельцем, после согласования данных из раздела 9.

## 1. Целевая схема

```text
Клиент
 ├─ L0  NL-1:443   VLESS + REALITY + XHTTP,  flow пусто,  SNI www.microsoft.com   основной
 ├─ L0  NL-1:8443  VLESS + REALITY + Vision, flow vision, SNI www.microsoft.com   iOS
 ├─ L1  RU-2:443 → NL-2:443  VLESS + REALITY + Vision, SNI российская маска      мобильные сети
 ├─ L0  RU-1:443 → NL-1:443  тот же XHTTP через российский адрес                 если режут зарубежные IP
 ├─ L0  RU-1:8443 → NL-1:8443                                                    iOS через RU
 └─ L2  WebRTC (olcRTC / Яндекс.Телемост), CDN Cloudflare                        аварийный, Wi-Fi
```

| Слой | Вход | Транспорт | flow | Маска | Кому |
|---|---|---|---|---|---|
| 0 | NL-1:443 | XHTTP | нет | `www.microsoft.com` | все, основной |
| 0 | NL-1:8443 | raw (TCP) | `xtls-rprx-vision` | `www.microsoft.com` | iOS, запасной |
| 0 через RU | RU-1:443, :8443 | сырой TCP → NL-1 | как выше | как выше | сети, где режут зарубежные адреса |
| 1 | RU-2:443 → NL-2:443 | raw (TCP) | `xtls-rprx-vision` | российская, см. 6 | мобильные сети |
| 2 | WebRTC / CDN | — | — | — | Wi-Fi, когда не работает ничего |

RU-1 и RU-2 — только сырой проброс TCP (HAProxy). REALITY завершается на NL,
поэтому российский узел не расшифровывает трафик клиентов и не хранит ключи.
Это уже принятое в проекте решение (`docs/ANTI_CENSORSHIP_AUDIT.md`, п. 10);
полноценный Xray-ретранслятор на RU не используется намеренно.

## 2. Что сейчас и почему нельзя просто «включить 443 на DE»

Факты из репозитория и вывода владельца:

- DE: Hiddify Manager v0.8.4, Xray 24.12.31, VLESS + TCP + REALITY + Vision на
  **DE:2096**, маска `www.apple.com`; вход gRPC на 2097.
- **DE:443 занят Caddy (сайт), DE:8443 — панель Hiddify Manager.** Порт 443 для
  слоя 0 на DE свободен только после переноса сайта (п. 5.3 аудита).
- RU: DNAT 443, 2087, 8443 → DE:2096, плюс проброс UDP 36099 (Hysteria2).
- `deploy/four_node/` — стенд из четырёх VPS, **не развёрнут**: VLESS + REALITY
  (без XHTTP) на NL, HAProxy на RU.

Отсюда: слои 0 и 1 ставятся на **новые узлы** (NL-1, NL-2, RU-1, RU-2 из
`deploy/four_node`), а действующий DE:2096 остаётся работать до приёмки. Ни один
существующий конфиг не удаляется и не перезаписывается.

## 3. Что меняется

Новые файлы (ничего не перезаписывают):

| Файл | Назначение |
|---|---|
| `deploy/layered/generate.py` | собирает комплект: конфиги Xray, HAProxy, ссылки; секреты только в приватный каталог |
| `deploy/layered/templates/nl1-config.json.in` | сервер NL-1: XHTTP/443 + raw/8443 |
| `deploy/layered/templates/nl2-config.json.in` | сервер NL-2: raw/443 под российской маской |
| `deploy/layered/templates/ru1-haproxy.cfg.in` | RU-1: проброс 443 и 8443 в NL-1 |
| `deploy/layered/templates/ru2-haproxy.cfg.in` | RU-2: проброс 443 в NL-2 |
| `deploy/layered/check_cover.sh` | проверка маски с узла (TLS 1.3, h2, X25519, совместимость с REALITY) |
| `deploy/layered/olcrtc/*` | слой 2: WebRTC через Яндекс.Телемост |
| `deploy/layered/cloudflare/README.md` | слой 2: CDN Cloudflare (последний резерв) |
| `tests/test_layered_generate.py` | офлайн-тесты генератора: инвентарь, подстановка, ссылки |

Пакеты, которые нужно доустановить на новых VPS (Ubuntu 24.04):

```bash
apt-get update
apt-get install -y docker.io docker-compose-v2 curl openssl ca-certificates
# Xray и HAProxy не ставятся пакетами: они идут закреплёнными образами
# ghcr.io/xtls/xray-core:26.11.9@sha256:d42420dc… и
# haproxy:3.2-alpine@sha256:7816a980…
# TUN/ядро не нужны: схема работает в userspace через Xray + HAProxy.
```

На RU дополнительно — то, что уже есть в проекте: `scripts/net_tuning.sh`
(BBR, fq, MSS clamp) и правила INPUT из `scripts/ru_firewall.sh`.

## 4. Порядок миграции

Каждая фаза обратима и не трогает действующий DE, пока не сказано иное.

### Фаза 0. Инвентарь и секреты (офлайн)

1. Приватный каталог вне репозитория (0700), в нём `inventory.json`:

```json
{
  "ru1": "<публичный IPv4 RU-1>",
  "ru2": "<публичный IPv4 RU-2>",
  "nl1": "<публичный IPv4 NL-1>",
  "nl2": "<публичный IPv4 NL-2>",
  "cover_main": "www.microsoft.com",
  "cover_ru": "www.gosuslugi.ru"
}
```

2. Сборка комплекта (ключи делает сам Xray, в вывод не попадают):

```bash
python3 deploy/layered/generate.py \
  --inventory /private/inventory.json \
  --output /private/layered-bundle \
  --xray /trusted/path/xray
```

3. Результат: `nl1/`, `nl2/` (config.json + compose.yaml), `ru1/`, `ru2/`
(haproxy.cfg + compose.yaml), `vless-links.txt` (0600), `README.txt`.
Каталог собирается только вне репозитория; повторный запуск поверх существующего
каталога запрещён, чтобы не потерять ключи.

### Фаза 1. Проверить маски с самих выходов (до установки)

```bash
# На NL-1, NL-2 (после установки curl/openssl):
bash deploy/layered/check_cover.sh www.microsoft.com
bash deploy/layered/check_cover.sh <российская маска>
```

Скрипт проверяет TLS 1.3, HTTP/2, X25519 и совместимость с REALITY настоящим
Xray (`xray tls ping`, если бинарь есть, иначе curl/openssl). Маска обязана
отвечать **с того узла, где стоит Xray**: REALITY проксирует к ней рукопожатие.

### Фаза 2. NL-1 (слой 0)

```bash
# 1. Убедиться, что 443 и 8443 свободны и 443 не занят чужим сервисом.
ss -lntp | grep -E ':(443|8443)\b' || true

# 2. Конфиг и compose из приватного комплекта.
install -d -m 700 /opt/vpn-layered/nl1
install -m 600 /private/layered-bundle/nl1/config.json /opt/vpn-layered/nl1/config.json
install -m 600 /private/layered-bundle/nl1/compose.yaml /opt/vpn-layered/nl1/compose.yaml
cd /opt/vpn-layered/nl1
docker compose config -q
docker run --rm -v "$PWD/config.json:/etc/xray/config.json:ro" \
  ghcr.io/xtls/xray-core@sha256:d42420dca2014cbd06e24daad8a039b455b7d9e905cda1cf871254cfffda2149 \
  run -test -c /etc/xray/config.json

# 3. Firewall: 443 и 8443 только с адресов RU-1 и сетей клиентов.
ufw allow 22/tcp
ufw allow from <RU-1_IP> to any port 443 proto tcp
ufw allow from <RU-1_IP> to any port 8443 proto tcp
ufw allow 443/tcp
ufw allow 8443/tcp
ufw enable

# 4. Запуск и проверка.
docker compose up -d
docker compose logs --tail=20
```

Проверка снаружи (с любого ПК): `openssl s_client -connect <NL-1>:443 -servername
www.microsoft.com` должен показать сертификат **Microsoft**, TLS 1.3, ALPN h2 —
это и есть маскировка REALITY. Затем импорт ссылки и реальный трафик.

Откат: `docker compose down` и удалить каталог; 443 больше никто не держит.

### Фаза 3. NL-2 и RU-2 (слой 1)

1. NL-2: тот же порядок, что для NL-1, но порт только 443 и **доступ только с
   RU-2**:

```bash
ufw allow 22/tcp
ufw allow from <RU-2_IP> to any port 443 proto tcp
ufw enable
```

2. RU-2: `haproxy.cfg` с `bind :443` → `NL-2:443`, проверка конфига до запуска:

```bash
docker compose -p vpn-ru2 run --rm --no-deps haproxy \
  haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg
docker compose -p vpn-ru2 up -d
```

3. Проверить, что RU-2:443 отвечает сертификатом российской маски (openssl с
   `-servername`), и что на NL-2 в логах есть подключения с адреса RU-2.

Откат: на RU-2 `docker compose -p vpn-ru2 down`; NL-2 остаётся, но без проброса
недоступен снаружи (порт закрыт firewall).

### Фаза 4. RU-1 (слой 0 через российский адрес)

Тот же HAProxy, два фронтенда: 443 → NL-1:443 и 8443 → NL-1:8443. На NL-1
разрешить эти порты с адреса RU-1 (уже сделано в фазе 2). Проверка: с телефона в
сети оператора подключиться к `RU-1:443` (XHTTP) и `RU-1:8443` (iOS).

### Фаза 5. Выдача клиентам

Комплект даёт **ссылки** `vless://`, а не подписку панели. Пока новые узлы не
заведены в Hiddify Manager, они не попадают в подписку бота. Варианты, по
возрастанию объёма работ:

1. **Пилот на нескольких тестовых телефонах** — импорт ссылок вручную
   (`vless-links.txt`, файл 0600, передаётся только владельцу).
2. **Добавить входы в Xray на DE** (Hiddify-managed) по образцу
   `scripts/vless_transport.sh --apply`: XHTTP-вход и вход с российской маской,
   адреса — `scripts/vpn_entries.py --add`. Тогда бот выдаёт их подпиской.
   Ограничение: на DE 443 занят сайтом, поэтому XHTTP-вход появится на 209x, а
   сырой вход — только через RU-проброс; «настоящий» 443 остаётся за NL-узлами.
3. **Перевод панели** на Remnawave/Marzneshin/3x-ui (умеют XHTTP) — отдельный
   проект с переносом базы и подписок (`ANTI_CENSORSHIP_AUDIT.md`, п. 7).

Рекомендация: 1 → 2 (пилот и быстрый охват) → 3 (когда новые NL-узлы приняты).

### Фаза 6. Слой 2 (аварийный)

- WebRTC: `deploy/layered/olcrtc/` — сервер на NL-выходе, клиент на телефоне,
  комната Яндекс.Телемост.
- CDN: `deploy/layered/cloudflare/README.md` — только для Wi-Fi/роуминга, как
  последний резерв.

## 5. Ключи REALITY: генерация и хранение

Один ключ и один short ID на каждый вход: раскрытие одного не ведёт к другим.

```bash
# Ключевая пара X25519 (Xray сам печатает private и public):
xray x25519
#   PrivateKey: <43 символа>          → только в конфиг сервера, в секреты
#   Password (PublicKey): <43 символа> → в ссылку клиента (pbk=)

# UUID пользователя:
xray uuid

# Короткий short ID (8 байт hex):
openssl rand -hex 8
```

`generate.py` делает это сам: три независимые пары (XHTTP, raw/8443, российский
вход), три UUID, три short ID, путь XHTTP `/<8 hex>`. Приватный ключ есть только
в `nl*/config.json` (0600) внутри приватного каталога; в ссылках — только
публичный.

Правила хранения:

- `.env` и `secrets/` — только на сервере/в приватном каталоге, не в git
  (репозиторий публичный; `scripts/secret_scan.sh` это проверяет).
- Ротация: новый short ID и UUID — без переустановки; новый ключ — новый вход
  на свободном порту, затем удаление старого (в `vless_transport.sh` это уже
  отработано для DE).
- Смена маски = смена `target`/`serverNames` на сервере и `sni` в ссылке.

## 6. Выбор маски: проверенные ограничения

Требования REALITY к цели: TLS 1.3, HTTP/2 (ALPN), X25519, достижимость **с
выходного узла**. Плюс пассивная эвристика: имя и ASN адреса не должны явно
противоречить друг другу.

Что проверено сегодня на Xray 26.11.9 (локальный прогон, клиент `firefox`):

| Маска | TLS | h2 | REALITY |
|---|---|---|---|
| `www.microsoft.com` | 1.3 | да | **работает** |
| `ya.ru` | 1.3 | да | работает |
| `vk.com` | 1.3 | да | работает |
| `ozon.ru` | 1.3 | да | работает |
| `www.gosuslugi.ru` | 1.3 | да | **не работает**: `tls: invalid server key share` |
| `gosuslugi.ru` | 1.3 | нет (ALPN пусто) | не годится |
| `www.sberbank.ru` | 1.3 | да | не работает (та же ошибка) |
| `mail.ru` | 1.2 | да | не годится (нет TLS 1.3) |

Вывод: **«SNI gosuslugi.ru» в текущем виде нереализуем** — REALITY не
завершает рукопожатие с этой целью. Для слоя 1 брать российскую маску из
рабочих (`ya.ru`, `vk.com`, `ozon.ru`) и подтверждать `check_cover.sh` с
конкретного NL-узла. Если владельцу принципиально нужен именно gosuslugi,
запасной вариант — не REALITY, а XHTTP + собственный сертификат на российском
имени (без подмены сертификата смысла в маске меньше) — это отдельное решение.

Xray 26.11.9 сам предупреждает: популярная цель (`www.microsoft.com`) повышает
вероятность блокировки IP, как и прослушивание не-443 портов (8443). Это
компромисс, заложенный в требованиях; при появлении замеров стоит проверить
менее популярную цель из той же сети, что и хостинг (RealiTLScanner, п. 4.1
аудита).

## 7. Клиенты

| Клиент | L0 XHTTP/443 | L0 raw/8443 | L1 RU-маска | Примечание |
|---|---|---|---|---|
| v2rayNG (Android, Xray) | да (1.9+) | да | да | основной для XHTTP |
| Hiddify (sing-box) | зависит от версии ядра | да | да | XHTTP проверять на своей версии; иначе 8443 |
| Shadowrocket (iOS) | нет | да | да | iOS → 8443 |
| Streisand / Foxray (iOS) | проверять | да | да | Xray-ядро, XHTTP не гарантирован |
| NekoBox / sing-box | проверять | да | да | XHTTP в свежих сборках |

Порядок для любого клиента:

1. Импорт ссылки: «+» → «Импорт из буфера обмена» (v2rayNG), «Добавить профиль →
   из ссылки» (Shadowrocket), «New profile → Import from clipboard» (Hiddify).
2. Проверить поля: `security=reality`, `sni` = маска, `fp=firefox`, `pbk`,
   `sid`, `flow` (у XHTTP пусто, у 8443 `xtls-rprx-vision`).
3. Подключиться и проверить: внешний IP ≠ домашний, `whoer`/`2ip` показывают
   NL; DNS не течёт (в клиенте «Remote DNS» / DoH).
4. На iPhone — только 8443 (XHTTP + REALITY на iOS не работает).
5. В мобильной сети, если NL не отвечает, — ссылка `RU-2` (слой 1).
6. Если не работает ничего — слой 2 (olcRTC), только Wi-Fi.

Ссылки в `vless-links.txt` — шесть штук: NL-1 XHTTP, NL-1 raw/8443, RU-1 XHTTP,
RU-1 raw/8443, RU-2 (слой 1), NL-2 (слой 1 напрямую, для проверки).

## 8. Риски и что не делать

1. **Не ставить 443 XHTTP на DE, пока там Caddy.** Сначала перенос сайта
   (`ANTI_CENSORSHIP_AUDIT.md`, п. 5.3).
2. **Не открывать NL-2:443 всему интернету**: вход с российской маской
   предназначен только для RU-2, иначе адрес NL-2 получает лишнюю заметность.
3. **Не использовать Cloudflare как основной путь**: с середины 2025 ТСПУ режет
   его, у проекта уже был разрыв туннеля каждые ~3 минуты.
4. **Не ставить узлы в Hetzner/OVH/DigitalOcean**: диапазоны облаков чаще
   блокируют; проверять ASN и репутацию IP до покупки.
5. **Не расшифровывать трафик на RU.** Xray-ретранслятор на российской VPS —
   юридический и репутационный риск; сырой TCP-проброс его не создаёт.
6. **Не обещать автопереключение.** В v2rayNG/Sing-box failover настраивается
   клиентом; серверного переключения между NL-1 и NL-2 нет (разные ключи).
7. **Помнить про UDP.** Схема покрывает TCP; Hysteria2/AmneziaWG остаются
   отдельными путями для сетей, где UDP живёт лучше.

## 9. Что нужно от владельца перед следующим шагом

Без этих данных дальше — только шаблоны; реальные значения в конфиги не
подставляются.

1. Публичные IPv4 и провайдер/ASN четырёх узлов (RU-1, RU-2, NL-1, NL-2).
2. ОС и версия на каждом (Ubuntu 24.04?), свободен ли 443.
3. Подтверждение SSH-доступа и способ сверки отпечатков хостов.
4. Решение по DE: переносить ли сайт с 443 (иначе слой 0 на DE невозможен).
5. Российская маска: `ya.ru` / `vk.com` / `ozon.ru` (рабочие) или тест другой;
   `www.gosuslugi.ru` отклонена по факту (раздел 6).
6. Для слоя 2: домен для CDN, комната Яндекс.Телемост, готовность ставить
   бета-клиент olcRTC.
7. Тестовые устройства и операторы для замеров (Android/iOS, какой сети).
