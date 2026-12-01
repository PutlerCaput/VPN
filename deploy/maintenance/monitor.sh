#!/usr/bin/env bash
# Server availability monitor: site, containers, disk, freshness of backups.
# Sends one Telegram message through the bot when something is wrong.
set -euo pipefail

REPO="${REPO:-/root/VPN}"
STATE="${STATE:-/var/lib/vpn-monitor}"
BOT_CONTAINER="${BOT_CONTAINER:-node-rental-bot-1}"
WEB_CONTAINER="${WEB_CONTAINER:-node-rental-web-1}"
BACKUP_DIR="${BACKUP_DIR:-/root/server-backups}"
SITE="${SITE:-https://app.cyberdefency.com/healthz}"
mkdir -p "$STATE"

PROBLEMS=()
note() { PROBLEMS+=("$1"); }

code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$SITE" 2>/dev/null || true)
[[ "${code:-000}" == "200" ]] || note "сайт /healthz = ${code:-000}"

bot=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$BOT_CONTAINER" 2>/dev/null || true)
[[ "${bot:-missing}" == "healthy" || "${bot:-missing}" == "running" ]] || note "бот: ${bot:-missing}"

web=$(docker inspect -f '{{.State.Status}}' "$WEB_CONTAINER" 2>/dev/null || true)
[[ "${web:-missing}" == "running" ]] || note "веб: ${web:-missing}"

used=$(df -P / | awk 'NR==2 {gsub("%",""); print $5}')
[[ "${used:-0}" -lt 90 ]] || note "диск занят ${used}%"

latest=$(ls -t "$BACKUP_DIR"/*.age 2>/dev/null | head -1 || true)
if [[ -z "$latest" ]]; then
    note "нет резервных копий"
else
    age_h=$(( ($(date +%s) - $(stat -c %Y "$latest")) / 3600 ))
    [[ "$age_h" -le 36 ]] || note "последняя копия ${age_h} ч назад"
fi

stamp="$(date -Is)"
if ((${#PROBLEMS[@]})); then
    msg="🚨 Мониторинг: ${PROBLEMS[*]}"
    printf '%s %s\n' "$stamp" "$msg" >>"$STATE/alerts.log"
    docker exec "$BOT_CONTAINER" python scripts/send_backup.py text "$msg" >/dev/null 2>&1 || true
    exit 1
fi
printf '%s ok\n' "$stamp" >>"$STATE/alerts.log"
