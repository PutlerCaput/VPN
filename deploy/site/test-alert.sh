#!/usr/bin/env bash
# Send one test message to the admin chat using the alert credentials.
# Usage: test-alert.sh --b64 <base64-utf8-text>   or   test-alert.sh "text"
set -euo pipefail
set -a
. /etc/cyberdefency-alert.env
set +a
if [[ "${1:-}" == "--b64" ]]; then
  msg="$(printf '%s' "${2:?}" | base64 -d)"
else
  msg="${1:-Test message from Cyberdefency}"
fi
code=$(curl -s -o /tmp/tg.out -w '%{http_code}' --max-time 15 \
  -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
  -d "chat_id=${TELEGRAM_ALERT_CHAT_ID}" --data-urlencode "text=${msg}")
echo "telegram http=${code}"
grep -o '"ok":[a-z]*' /tmp/tg.out || true
rm -f /tmp/tg.out
