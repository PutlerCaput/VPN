#!/usr/bin/env bash
# Обновление всех ресурсов проекта: геоданные, образы контейнеров, пакеты ОС.
# Запускается таймером vpn-maintenance.timer; вручную: vpn-maintenance.sh
set -euo pipefail

REPO="${REPO:-/root/VPN}"
log() { printf '[%s] %s\n' "$(date -Is)" "$*"; }

# Never let a package ask questions: an interactive debconf prompt (for example
# console-setup) blocks dpkg and leaves apt holding its lock for hours.
export DEBIAN_FRONTEND=noninteractive
export DEBCONF_NONINTERACTIVE_SEEN=true
export APT_LISTCHANGES_FRONTEND=none
export NEEDRESTART_MODE=a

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
    if fuser -s /var/lib/dpkg/lock-frontend 2>/dev/null; then
        log "apt: lock is held by another process, skip this run"
    else
        log "apt: update"
        apt-get update -qq
        log "apt: upgrade"
        apt-get -y -qq upgrade
    fi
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
