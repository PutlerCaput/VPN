#!/usr/bin/env bash
# Deploy the built site to the Sweden server (direct serving, no Cloudflare).
# Usage: SERVER=root@<ip-or-host> ./deploy.sh
set -euo pipefail

SERVER="${SERVER:?set SERVER=root@<server> first}"
DIST="$(dirname "$0")/../../site/dist"

if [[ ! -d "$DIST" ]]; then
  echo "site/dist not found; run: (cd ../../site && npm run build)" >&2
  exit 1
fi

ssh "$SERVER" "mkdir -p /var/www/cyberdefency"
rsync -av --delete "$DIST/" "$SERVER:/var/www/cyberdefency/"
ssh "$SERVER" "nginx -t && systemctl reload nginx"
echo "deployed to $SERVER"
