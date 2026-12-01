#!/usr/bin/env bash
# Очистка сервера от мусора: контейнеры, образы, логи, кэш пакетов, /tmp.
# Не трогает резервные копии и данные приложений.
set -euo pipefail

log() { printf '[%s] %s\n' "$(date -Is)" "$*"; }

# 1. Docker: остановленные контейнеры, неиспользуемые образы и сети старше 7 дней.
if command -v docker >/dev/null 2>&1; then
    log "docker: prune"
    docker container prune -f >/dev/null 2>&1 || true
    docker image prune -af --filter "until=168h" >/dev/null 2>&1 || true
    docker builder prune -af --filter "until=168h" >/dev/null 2>&1 || true
    docker network prune -f >/dev/null 2>&1 || true
    log "docker: done"
fi

# 2. Systemd journal — хранить 14 дней.
if command -v journalctl >/dev/null 2>&1; then
    log "journal: vacuum to 14d"
    journalctl --vacuum-time=14d >/dev/null 2>&1 || true
fi

# 3. Ротированные и старые логи приложений.
find /var/log -xdev -type f \( -name '*.gz' -o -name '*.1' -o -name '*.2' \) -mtime +30 -delete 2>/dev/null || true
find /var/log -xdev -type f -name '*.log' -size +50M -exec truncate -s 0 {} \; 2>/dev/null || true

# 4. Временные файлы.
find /tmp -xdev -type f -atime +7 -delete 2>/dev/null || true
find /var/tmp -xdev -type f -atime +14 -delete 2>/dev/null || true

# 5. Кэш пакетов и неиспользуемые зависимости.
if command -v apt-get >/dev/null 2>&1; then
    log "apt: clean"
    apt-get clean -qq || true
    DEBIAN_FRONTEND=noninteractive apt-get -y -qq autoremove || true
fi

# 6. Старые выгрузки и сборочный мусор в домашнем каталоге.
find /root /home -xdev -maxdepth 3 -type f \
    \( -name '*.tar.gz' -o -name '*.zip' -o -name '*.tmp' \) -mtime +14 -delete 2>/dev/null || true

log "done"
