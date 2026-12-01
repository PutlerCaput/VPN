# Автообслуживание сервера

Два таймера systemd: ежедневное обновление ресурсов и еженедельная очистка.

| Таймер | Расписание | Что делает |
|---|---|---|
| `vpn-maintenance.timer` | ежедневно 04:30 ±30 мин | `update_geodata.sh` (geosite/geoip/security), `docker compose pull` для `$REPO` и `/root/hiddify`, `apt upgrade`, `git pull --ff-only` |
| `vpn-cleanup.timer` | воскресенье 05:30 ±30 мин | `docker prune` (старше 7 дней), journal → 14 дней, ротированные логи >30 дней, логи >50 МБ, `/tmp` >7 дней, `/var/tmp` >14 дней, `apt clean`/`autoremove`, архивы в `/root` >14 дней |

## Установка на сервер

```bash
install -m 700 auto_update.sh auto_clean.sh /root/VPN/deploy/maintenance/
install -m 644 vpn-maintenance.service vpn-maintenance.timer \
               vpn-cleanup.service vpn-cleanup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now vpn-maintenance.timer vpn-cleanup.timer
systemctl list-timers --all | grep vpn-
```

Ручной запуск и проверка:

```bash
systemctl start vpn-maintenance.service && journalctl -u vpn-maintenance -n 20
systemctl start vpn-cleanup.service    && journalctl -u vpn-cleanup -n 20
```

## Границы

- Резервные копии (`*.age`, `*.bak`) **не** удаляются автоматически — их
  ротация остаётся по `docs/BACKUPS.md`.
- `docker compose pull` только скачивает образы; перезапуск контейнеров —
  отдельное действие (обновление образа может изменить поведение).
- `apt upgrade` не перезагружает сервер: если требуется перезагрузка, система
  сообщит об этом в `journalctl` и `/var/run/reboot-required`.
- При сбоях обновления скрипт пишет `FAILED` в лог, но не восстанавливает
  предыдущее состояние — проверяйте `journalctl -u vpn-maintenance`.
