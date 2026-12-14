#!/usr/bin/env python3
"""Write /etc/cyberdefency-alert.env from the bot's .env (no secret is printed)."""

import pathlib

src = pathlib.Path("/root/VPN/.env")
if not src.is_file():
    raise SystemExit("bot env not found")
vals = {}
for line in src.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    vals[key.strip()] = value.strip().strip('"').strip("'")

token = vals.get("BOT_TOKEN", "")
chat = vals.get("ADMIN_TELEGRAM_ID", "")
if not token or not chat:
    raise SystemExit("BOT_TOKEN or ADMIN_TELEGRAM_ID missing")

out = pathlib.Path("/etc/cyberdefency-alert.env")
out.write_text(
    f"TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_ALERT_CHAT_ID={chat}\n",
    encoding="utf-8",
)
out.chmod(0o600)
print("alert env written")
