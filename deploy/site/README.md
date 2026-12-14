# Раздача сайта напрямую с сервера (обход блокировок Cloudflare-подсетей)

Когда оператор (например, ЭР-Телеком) блокирует IP/SNI Cloudflare, сайт
`cyberdefency.com` не открывается. Сайт отдаётся напрямую с сервера в Швеции:
nginx слушает внутренний порт 8443, а SNI-шлюз панели Hiddify (rpxy-l4)
направляет TLS для `cyberdefency.com` на этот порт. DNS указывает на IP сервера
без Cloudflare-прокси.

## Схема

```
клиент → :443 rpxy-l4 (SNI cyberdefency.com) → 127.0.0.1:8443 nginx (TLS, PROXY v2)
```

- nginx: `/etc/nginx/sites-available/cyberdefency` (`nginx.conf` в этом каталоге);
  сайт в `/var/www/cyberdefency`.
- Сертификаты: Let's Encrypt, выпуск/продление через certbot DNS-01
  (Cloudflare API-токен в `/root/.secrets/cloudflare.ini`).
- SNI-блок: дописывается в
  `/opt/hiddify-manager/generated/rust-rpxy-l4.toml` (в контейнере
  `hiddify-hiddifymanager-1`). Панель Hiddify перегенерирует этот файл при
  применении настроек, поэтому cron (`*/5 * * * *`, скрипт `ensure-sni.sh`)
  восстанавливает блок автоматически.
- `deploy.sh` выкладывает `site/dist` на сервер (rsync) и перезапускает nginx.

## Разово, на сервере

```bash
apt update && apt install -y nginx certbot python3-certbot-dns-cloudflare
mkdir -p /var/www/cyberdefency
# nginx.conf -> /etc/nginx/sites-available/cyberdefency
ln -s /etc/nginx/sites-available/cyberdefency /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl enable --now nginx
printf 'dns_cloudflare_api_token = <CF_TOKEN>\n' > /root/.secrets/cloudflare.ini
chmod 600 /root/.secrets/cloudflare.ini
certbot certonly --dns-cloudflare --dns-cloudflare-credentials /root/.secrets/cloudflare.ini \
  -d cyberdefency.com -d www.cyberdefency.com --agree-tos --non-interactive \
  -m admin@cyberdefency.com --deploy-hook 'systemctl reload nginx'
```

## Деплой

```bash
cd site && npm run build
SERVER=root@<ip-сервера> bash ../deploy/site/deploy.sh
# или вручную: rsync -av --delete site/dist/ root@<server>:/var/www/cyberdefency/
```

## DNS

В Cloudflare: A-записи `cyberdefency.com` и `www.cyberdefency.com` →
IP сервера, **прокси выключен** (DNS only). Workers-привязку домена
(`custom_domain` в `site/wrangler.toml`) не возвращать — wrangler перепишет
A-записи плейсхолдерами Workers.

## Мониторинг и алерты

`status-check.sh` (cron каждые 5 минут) проверяет сайт, балансировщик и базу и
пишет `/var/www/cyberdefency/status.json`. При переходе «всё ок → сбой» он
отправляет сообщение в Telegram, если заданы переменные окружения:

- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALERT_CHAT_ID` — берутся из `.env` бота
  (`setup-alert-env.py` пишет их в `/etc/cyberdefency-alert.env`, режим 600);
- cron-строка подключает env перед запуском:
  `sh -c 'set -a; . /etc/cyberdefency-alert.env; set +a; /opt/cyberdefency/site/status-check.sh'`;
- проверка отправки: `test-alert.sh --b64 <base64-текст>`.

Важно: в пользовательском crontab root **нет** поля пользователя — строка вида
`*/5 * * * * root /opt/...` падает с `root: not found`.

## Ограничения

- Cloudflare Web Analytics с отключением прокси не получает события; замените
  на логи nginx или другой счётчик.
- Установщик раздаётся с сервера: nginx location `/download/` → каталог
  `/var/www/cyberdefency-releases/` (вне корня сайта, чтобы rsync-деплой его не
  удалял). Манифест обновлений `releases/latest.json` указывает на
  `https://cyberdefency.com/download/cyberdefency-setup.exe`; при выпуске новой
  версии положите exe в этот каталог и обновите `sha256` в манифесте.
- Preview-деплои PR (`pr-*.cyberdefency.com`) остаются на Cloudflare Workers.
