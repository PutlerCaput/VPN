#!/usr/bin/env bash
# Обновление всех ресурсов проекта: геоданные, образы контейнеров, пакеты ОС.
# Запускается таймером vpn-maintenance.timer; вручную: vpn-maintenance.sh
set -euo pipefail

REPO="${REPO:-/root/VPN}"
log() { printf '[%s] %s\n' "$(date -Is)" "$*"; }

# 1. Геоданные маршрутизации (geosite/geoip/security) — без перезапуска.
if [[ -x "$REPO/deploy/xray/update_geodata.sh" ]]; then
    log "geodata: start"
    (cd "$REPO/deploy/xray" && ./update_geodata.sh) || log "geodata: FAILED (kept previous files)"
else
    log "geodata: script not found, skip"
fi

# 2. Образы docker: основной стек и панель Hiddify (если развёрнута).
if command -v docker >/dev/null 2>&1; then
    for dir in "$REPO" /root/hiddify; do
        if [[ -f "$dir/docker-compose.yml" ]]; then
            log "images: pull in $dir"
            (cd "$dir" && docker compose pull -q) || log "images: pull FAILED in $dir"
        fi
    done
else
    log "docker: not installed, skip"
fi

# 3. Пакеты ОС и обновления безопасности.
if command -v apt-get >/dev/null 2>&1; then
    log "apt: update"
    DEBIAN_FRONTEND=noninteractive apt-get update -qq
    log "apt: upgrade"
    DEBIAN_FRONTEND=noninteractive apt-get -y -qq upgrade
else
    log "apt: not available, skip"
fi

# 4. Обновления конфигурации бота и веб-слоя из git.
if [[ -d "$REPO/.git" ]]; then
    before=$(cd "$REPO" && git rev-parse HEAD)
    log "git: fast-forward"
    (cd "$REPO" && git fetch -q origin && git merge --ff-only -q origin/main) \
        || log "git: update FAILED (local changes?)"
    after=$(cd "$REPO" && git rev-parse HEAD)
    if [[ "$before" != "$after" ]]; then
        log "bot: code changed, rebuilding container"
        (cd "$REPO" && docker compose up -d --build bot) || log "bot: rebuild FAILED"
    else
        log "bot: code unchanged, no rebuild"
    fi
fi

log "done"
