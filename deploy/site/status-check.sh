#!/usr/bin/env bash
# Health checks for the /status/ page: writes /var/www/cyberdefency/status.json
# every run. Install: cron */5 * * * * root /opt/cyberdefency/site/status-check.sh
set -euo pipefail

OUT=/var/www/cyberdefency/status.json
HIST=/var/lib/cyberdefency-status/uptime.log
mkdir -p "$(dirname "$HIST")"

now=$(date +%s)
results=""
ok_all=1

# Optional Telegram alert on an ok -> fail transition. Set TELEGRAM_BOT_TOKEN
# and TELEGRAM_ALERT_CHAT_ID to enable; the token never touches the shell log.
BOT_TOKEN="${TELEGRAM_BOT_TOKEN:-}"
ALERT_CHAT="${TELEGRAM_ALERT_CHAT_ID:-}"

send_alert() {
  local text="$1"
  if [[ -n "$BOT_TOKEN" && -n "$ALERT_CHAT" ]]; then
    curl -sS --max-time 10 \
      "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
      --data-urlencode "chat_id=${ALERT_CHAT}" \
      --data-urlencode "text=${text}" >/dev/null || true
  fi
}

# name|host|port — checks run from the server itself.
checks=(
  "Сайт HTTPS|127.0.0.1|443"
  "Балансировщик (HTTP)|127.0.0.1|80"
  "База панели|127.0.0.1|3306"
)

for entry in "${checks[@]}"; do
  IFS='|' read -r name host port <<<"$entry"
  start=$(date +%s%N)
  if timeout 4 bash -c "</dev/tcp/$host/$port" 2>/dev/null; then
    ok=1
  else
    ok=0
    ok_all=0
  fi
  ms=$(( ($(date +%s%N) - start) / 1000000 ))
  results+="$name|$ok|$ms;"
done

echo "$now $ok_all" >>"$HIST"

# Alert on ok -> fail transitions only (no repeat spam while it stays down).
LAST_STATE=/var/lib/cyberdefency-status/last_ok
prev_ok=1
if [[ -f "$LAST_STATE" ]]; then
  prev_ok=$(cat "$LAST_STATE")
fi
if [[ "$ok_all" == "0" && "$prev_ok" != "0" ]]; then
  send_alert "🔴 Cyberdefency: сбой проверки статуса (${now}). Подробнее: https://cyberdefency.com/status/"
fi
echo "$ok_all" >"$LAST_STATE"

python3 - "$results" "$now" "$HIST" "$OUT" <<'PY'
import json
import sys

results, now, hist, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
checks = []
for part in results.split(";"):
    if not part:
        continue
    name, ok, ms = part.split("|")
    checks.append({"name": name, "ok": int(ok), "latency_ms": int(ms)})
all_ok = all(c["ok"] for c in checks)

cutoff = now - 30 * 24 * 3600
total = okn = 0
with open(hist, encoding="utf-8") as fh:
    for line in fh:
        try:
            ts, status = line.split()
        except ValueError:
            continue
        if int(ts) < cutoff:
            continue
        total += 1
        if status == "1":
            okn += 1
percent = round(100.0 * okn / total, 2) if total else 100.0

data = {
    "updated_at": now,
    "all_ok": all_ok,
    "uptime_30d": percent,
    "checks": checks,
}
with open(out, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False)
PY
chmod 644 "$OUT"
