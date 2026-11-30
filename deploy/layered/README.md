# Многоуровневый комплект: XHTTP + REALITY, резерв через RU, аварийный WebRTC

Готовые конфиги и генератор для схемы из
[docs/LAYERED_MIGRATION_2026-11-29.md](../../docs/LAYERED_MIGRATION_2026-11-29.md).
Ничего не развёрнуто; генератор не подключается к серверам.

| Узел | Порты | Входы |
|---|---|---|
| NL-1 | 443, 8443 | VLESS + REALITY + XHTTP (443, flow пусто), VLESS + REALITY + Vision (8443, `xtls-rprx-vision`) |
| NL-2 | 443 | VLESS + REALITY + Vision под российской маской |
| RU-1 | 443, 8443 | сырой TCP в NL-1 (HAProxy) |
| RU-2 | 443 | сырой TCP в NL-2 (HAProxy) |

RU никогда не расшифровывает трафик: REALITY завершается на NL.

## Состав

```text
deploy/layered/
  generate.py                     сборка комплекта из приватного inventory.json
  check_cover.py                  проверка маски на выходном узле
  templates/                      JSON-конфиги Xray и HAProxy с {{метками}}
  olcrtc/                         слой 2: WebRTC через Яндекс.Телемост
  cloudflare/                     слой 2: CDN Cloudflare (последний резерв)
```

Конфиги — это шаблоны с `{{МЕТКАМИ}}`: так JSON остаётся читаемым, а приватные
значения (ключи, UUID, адреса) не попадают в репозиторий. Подставляет
`generate.py`; он же проверяет результат `xray run -test`, если передан `--xray`.

## Сборка

```bash
# 1. Приватный каталог вне репозитория.
umask 077
mkdir -p "$HOME/.vpn-private" && chmod 700 "$HOME/.vpn-private"
cat > "$HOME/.vpn-private/inventory.json" <<'JSON'
{
  "ru1": "<IPv4 RU-1>",
  "ru2": "<IPv4 RU-2>",
  "nl1": "<IPv4 NL-1>",
  "nl2": "<IPv4 NL-2>",
  "cover_main": "www.microsoft.com",
  "cover_ru": "ya.ru"
}
JSON

# 2. Сборка. Ключи делает сам Xray (26.11.9), в вывод не попадают.
python3 deploy/layered/generate.py \
  --inventory "$HOME/.vpn-private/inventory.json" \
  --output "$HOME/.vpn-private/bundle" \
  --xray "$(command -v xray)"
```

`cover_main` и `cover_ru` можно опустить — подставятся `www.microsoft.com` и
`ya.ru`. `www.gosuslugi.ru` не подходит: REALITY не завершает с ним рукопожатие
(проверено, см. раздел 6 документа миграции).

Результат: `nl1/`, `nl2/` (config.json + compose.yaml), `ru1/`, `ru2/`
(haproxy.cfg + compose.yaml), `vless-links.txt` (шесть ссылок), `README.txt`.
Повторный запуск в существующий каталог запрещён — ключи не перезаписываются.

## Проверка перед запуском

```bash
# На NL-1 и NL-2, с той же машины, что будет обслуживать REALITY:
python3 deploy/layered/check_cover.py www.microsoft.com
python3 deploy/layered/check_cover.py ya.ru

# Синтаксис конфигов тем же образом, что закреплён в CI:
docker run --rm -v "$PWD/config.json:/etc/xray/config.json:ro" \
  ghcr.io/xtls/xray-core@sha256:d42420dca2014cbd06e24daad8a039b455b7d9e905cda1cf871254cfffda2149 \
  run -test -c /etc/xray/config.json

docker compose -p vpn-ru1 run --rm --no-deps haproxy \
  haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg
```

`check_cover.py` без `--plain-only` поднимает временные Xray-сервер и клиент на
loopback, прогоняет один HTTPS-запрос через REALITY и удаляет временный каталог.
Если Xray на узле ещё не установлен, доступен режим `--plain-only` (только
TLS 1.3 / h2 / X25519).

## Запуск и сеть

```bash
# NL-1
install -d -m 700 /opt/vpn-layered/nl1
install -m 600 bundle/nl1/config.json /opt/vpn-layered/nl1/
install -m 600 bundle/nl1/compose.yaml /opt/vpn-layered/nl1/
cd /opt/vpn-layered/nl1 && docker compose up -d

# NL-2 — то же для bundle/nl2
# RU-1 / RU-2 — то же для bundle/ru1 и bundle/ru2
```

Firewall (ufw):

```bash
# NL-1: 443 и 8443 для RU-1 и для клиентских сетей, которые ходят напрямую.
ufw allow 22/tcp
ufw allow from <RU-1_IP> to any port 443 proto tcp
ufw allow from <RU-1_IP> to any port 8443 proto tcp
ufw allow 443/tcp
ufw allow 8443/tcp

# NL-2: только RU-2, иначе российская маска светит адресом NL-2.
ufw allow 22/tcp
ufw allow from <RU-2_IP> to any port 443 proto tcp
```

На RU входной firewall — `scripts/ru_firewall.sh` (INPUT) и `scripts/net_tuning.sh`
(BBR, fq, MSS clamp). AmneziaWG и действующие пробросы на старом RU не трогать.

## Откат

```bash
docker compose -p vpn-ru2 down      # снять проброс
docker compose -p vpn-nl1 down      # погасить выход; 443/8443 освобождаются
rm -rf /opt/vpn-layered             # убрать файлы (ключи остаются в bundle)
```

Порядок безопасного отката: сначала клиенты переводятся на прежний вход, затем
гасятся новые узлы. Действующий DE:2096 не затрагивается на всех шагах.

## Ограничения

- XHTTP + REALITY на iOS не работает — для iPhone только вход 8443 (raw + Vision).
- `www.microsoft.com` — популярная цель; Xray сам предупреждает о риске
  блокировки IP. Менее популярную цель выбирать по сканеру соседей.
- 8443 — не-443 порт; это тоже признак, но он нужен для iOS.
- Cloudflare-вариант слоя 2 — только Wi-Fi: в РФ его режут с середины 2025.
- olcRTC — beta; сервер и клиент обновлять одновременно.
- Ссылки из `vless-links.txt` — секрет: не в git, не в чат, не в скриншоты.
