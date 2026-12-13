#!/usr/bin/env bash
# Rebuild the update manifest on the server from the installed exe.
# Usage: update-manifest.sh <version> [notes]
set -euo pipefail

VERSION="${1:?usage: update-manifest.sh <version> [notes]}"
NOTES="${2:-}"
EXE=/var/www/cyberdefency-releases/cyberdefency-setup.exe
MANIFEST=/var/www/cyberdefency/releases/latest.json

if [[ ! -f "$EXE" ]]; then
  echo "installer not found: $EXE" >&2
  exit 1
fi

SHA=$(sha256sum "$EXE" | awk '{print $1}')
python3 - "$VERSION" "$NOTES" "$SHA" <<'PY'
import json
import sys

version, notes, sha = sys.argv[1], sys.argv[2], sys.argv[3]
manifest = {
    "version": version,
    "notes": notes,
    "url": "https://cyberdefency.com/download/cyberdefency-setup.exe",
    "sha256": sha,
}
with open("/var/www/cyberdefency/releases/latest.json", "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, ensure_ascii=False, indent=2)
print(sha)
PY
chmod 644 "$MANIFEST"
echo "manifest updated: version=$VERSION sha256=$SHA"
