#!/usr/bin/env bash
# Re-applies the cyberdefency.com SNI route after the Hiddify panel
# regenerates /opt/hiddify-manager/generated/rust-rpxy-l4.toml.
# Run from cron every few minutes: */5 * * * * root /opt/cyberdefency/site/ensure-sni.sh
set -euo pipefail

CONF=/opt/hiddify-manager/generated/rust-rpxy-l4.toml
BLOCK=/opt/cyberdefency/site/sni-block.txt
CTR=hiddify-hiddifymanager-1

if docker exec "$CTR" grep -q cyberdefency_com_tls "$CONF" 2>/dev/null; then
  exit 0
fi
docker cp "$BLOCK" "$CTR":/tmp/sni-block.txt
docker exec "$CTR" sh -c "cat /tmp/sni-block.txt >> '$CONF' && systemctl restart hiddify-rpxy-l4"
echo "sni route re-applied: $(date -Is)"
