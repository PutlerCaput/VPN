# Слой 2, вариант B: CDN Cloudflare (последний резерв)

Только когда не работают ни NL, ни RU. Cloudflare в РФ режут с середины
2025 года, у проекта уже был разрыв Cloudflare Tunnel с RU каждые ~3 минуты
(`docs/NETWORK_RESILIENCE.md`). Считать это каналом для Wi-Fi и роуминга, а не
основным.

С REALITY через CDN нельзя: Cloudflare завершает TLS своим сертификатом, и
подменить рукопожатие нечем. Схема — **свой домен + свой сертификат**, VLESS +
XHTTP + TLS, край Cloudflare проксирует.

## Что нужно

1. Домен в Cloudflare (NS переданы), запись `cdn.example.com` → IP NL-выхода,
   оранжевое облако (proxied).
2. Сертификат на origin: Let's Encrypt для `cdn.example.com` (Caddy/certbot),
   режим Cloudflare SSL/TLS — **Full (strict)**.
3. Xray на origin с `security: tls` и путём `/health` или случайным `/<8 hex>`.
4. Клиент с поддержкой XHTTP (v2rayNG, Xray-core). Hiddify/sing-box — проверять.

## Конфиг origin (фрагмент, вставить вход в конфиг Xray)

```json
{
  "tag": "cf-xhttp-tls-443",
  "listen": "0.0.0.0",
  "port": 443,
  "protocol": "vless",
  "settings": {
    "clients": [{ "id": "<UUID>", "flow": "", "email": "cf-cdn" }],
    "decryption": "none"
  },
  "streamSettings": {
    "network": "xhttp",
    "security": "tls",
    "tlsSettings": {
      "serverName": "cdn.example.com",
      "certificates": [
        {
          "certificateFile": "/etc/letsencrypt/live/cdn.example.com/fullchain.pem",
          "keyFile": "/etc/letsencrypt/live/cdn.example.com/privkey.pem"
        }
      ],
      "alpn": ["h2", "http/1.1"]
    },
    "xhttpSettings": { "host": "cdn.example.com", "path": "/<8 hex>", "mode": "auto" }
  }
}
```

Ключ REALITY здесь не нужен: TLS настоящий, сертификат свой. UUID — отдельный,
не тот, что на NL-узлах.

## Ссылка клиента

```text
vless://<UUID>@cdn.example.com:443?encryption=none&security=tls&sni=cdn.example.com&fp=firefox&type=xhttp&host=cdn.example.com&path=%2F<8 hex>&mode=packet-up#L2 CDN
```

Через CDN использовать `mode=packet-up` (несколько POST-запросов): край
Cloudflare не держит длинный дуплексный поток. `stream-one` оставить для прямых
входов.

## Проверка

```bash
# Сертификат и ALPN снаружи (должен быть сертификат Cloudflare, не origin):
curl -sv --tlsv1.3 --http2 https://cdn.example.com/ -o /dev/null
# Origin напрямую (должен быть сертификат Let's Encrypt):
curl -sv --resolve cdn.example.com:443:<NL_IP> https://cdn.example.com/ -o /dev/null
```

Затем импорт ссылки и реальный трафик. Если Cloudflare режется — канал
непригоден, возврат к слою 1.

## Ограничения

- Скорость и стабильность зависят от края Cloudflare и маршрута до него из РФ.
- Бесплатный тариф ограничивает WebSocket/XHTTP-потоки; большие файлы и видео —
  плохо.
- Свой сертификат и домен — ещё одна точка отказа (продление, DNS).
- Не хранить сертификаты и ключи в git; только на origin, 0600.
