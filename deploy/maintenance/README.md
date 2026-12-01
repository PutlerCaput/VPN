# Автообслуживание сервера

Таймеры systemd: обновление ресурсов, очистка и мониторинг доступности.

| Таймер | Расписание | Что делает |
|---|---|---|
| `vpn-maintenance.timer` | ежедневно 04:30 ±30 мин | `update_geodata.sh`, `docker compose pull`, `apt upgrade`, `git pull` + пересборка бота при изменении кода |
| `vpn-cleanup.timer` | воскресенье 05:30 ±30 мин | `docker prune` (>7 дней), journal → 14 дней, ротированные логи, `/tmp`, `apt clean` |
| `vpn-monitor.timer` | каждые 10 минут | `/healthz`, контейнеры бот/веб, диск >90%, свежесть бэкапов (>36 ч) → алерт в Telegram |
| `node-backup.timer` | ежедневно 03:20 UTC ±10 мин | шифрованный age-бэкап бота + MariaDB Hiddify + конфигов, offsite-копия в Telegram |
| `gmail-cleanup.timer` | воскресенье 06:30 ±30 мин | удаляет в корзину письма из «Спам»/«Промоакции», кроме платежей, чеков, кодов, договоров, банков, GitHub, Telegram и SignPath |

## Установка

```bash
install -m 700 auto_update.sh auto_clean.sh monitor.sh /root/VPN/deploy/maintenance/
install -m 644 vpn-maintenance.service vpn-maintenance.timer \
               vpn-cleanup.service vpn-cleanup.timer \
               vpn-monitor.service vpn-monitor.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now vpn-maintenance.timer vpn-cleanup.timer vpn-monitor.timer
```

## Бэкапы

```bash
bash scripts/install_backup.sh age1… --no-telegram   # или без флага — копия в Telegram
bash scripts/backup_all.sh                          # бэкап сейчас
bash scripts/backup_status.sh                       # статус
bash scripts/restore_backup.sh <архив.age> <ключ>   # проверка восстановления
```

Проверено: архив расшифровывается, `MANIFEST.sha256` сходится 18/18, внутри
`bot/bot.db`, `bot/.env`, `bot/secrets/`, `hiddify/mariadb.sql` (дамп MariaDB),
`hiddify/docker.env`, `hiddify/docker-compose.yml`.

## Границы

- Резервные копии старше 7 штук удаляются локально; вне сервера — Telegram
  (файл зашифрован age, без приватного ключа не открывается).
- Монитор шлёт сообщение через бота (`scripts/send_backup.py text`), поэтому
  алерты приходят в тот чат, куда бот отправляет бэкапы.
