# Раздача сайта напрямую с сервера (обход блокировок Cloudflare-подсетей)

Когда оператор (например, ЭР-Телеком) блокирует IP/SNI Cloudflare, сайт
`cyberdefency.com` перестаёт открываться. Решение — отдавать статический сайт
напрямую с сервера в Швеции (nginx), а DNS указывает на IP сервера без
Cloudflare-прокси.

## Разово, на сервере

```bash
apt update && apt install -y nginx certbot python3-certbot-nginx
mkdir -p /var/www/cyberdefency
# положить nginx.conf в /etc/nginx/sites-available/cyberdefency
ln -s /etc/nginx/sites-available/cyberdefency /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d cyberdefency.com -d www.cyberdefency.com
```

## Деплой

```bash
cd site && npm run build
SERVER=root@<ip-сервера> bash ../deploy/site/deploy.sh
```

## DNS

В Cloudflare DNS заменить A-запись `cyberdefency.com` на IP сервера и
**выключить прокси** (серая туча, DNS only). После этого трафик идёт мимо
Cloudflare. Аналитика Cloudflare Web Analytics при этом перестаёт работать —
замените её на серверные логи nginx или другой счётчик.

## Ограничения

- `releases.cyberdefency.com` (R2, установщики) остаётся на Cloudflare;
  если оператор блокирует и его, установщик раздавать тем же nginx
  (каталог `/var/www/cyberdefency/releases/`).
- Preview-деплои PR (`pr-*.cyberdefency.com`) остаются на Cloudflare Workers.
