"""Create a patched copy of flutter_v2ray 1.0.10 for the Android build.

Two upstream bugs are fixed:

1. ``V2rayVPNService`` starts through ``startForegroundService`` but never calls
   ``startForeground``, which crashes on Android 12+.
2. The DNS list from the Xray config is passed to ``VpnService.Builder
   .addDnsServer`` verbatim; DoH URLs are not IPs and abort tunnel setup.

Run this once before building the app (the app uses a path dependency):

    python client/mobile/scripts/sync_engine.py
"""

from __future__ import annotations

import io
import pathlib
import shutil
import sys
import tarfile
import urllib.request

VERSION = "1.0.10"
ARCHIVE = f"https://pub.dev/api/archives/flutter_v2ray-{VERSION}.tar.gz"
DEST = pathlib.Path(__file__).resolve().parents[1] / "third_party" / "flutter_v2ray"
SERVICE = (
    "android/src/main/java/com/github/blueboytm/flutter_v2ray/v2ray/services/"
    "V2rayVPNService.java"
)

FOREGROUND_IMPORTS = """import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.os.Build;
import androidx.core.app.NotificationCompat;
"""

FOREGROUND_METHOD = """
    private static final int FOREGROUND_NOTIFICATION_ID = 9911;

    /** Android 8+ requires startForeground right after startForegroundService. */
    private void startForegroundSafe() {
        try {
            String channelId = "flutter_v2ray_vpn";
            NotificationManager manager =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && manager != null) {
                NotificationChannel channel = new NotificationChannel(
                        channelId, "VPN", NotificationManager.IMPORTANCE_LOW);
                manager.createNotificationChannel(channel);
            }
            Notification notification = new NotificationCompat.Builder(this, channelId)
                    .setContentTitle("VPN")
                    .setContentText("Соединение защищено")
                    .setSmallIcon(android.R.drawable.ic_lock_lock)
                    .setPriority(NotificationCompat.PRIORITY_MIN)
                    .setOngoing(true)
                    .build();
            startForeground(FOREGROUND_NOTIFICATION_ID, notification);
        } catch (Throwable ignored) {
        }
    }

"""

DNS_OLD = """            for (int i = 0; i < serversArray.length(); i++) {
                String server = serversArray.getString(i);
                builder.addDnsServer(server);
            }"""

DNS_NEW = """            boolean anyDns = false;
            for (int i = 0; i < serversArray.length(); i++) {
                String server = serversArray.getString(i);
                // VpnService.Builder accepts literal IPs only; DoH entries are
                // resolved by the core over TCP.
                if (server == null || !server.matches("^[0-9a-fA-F:.]+$")) {
                    continue;
                }
                builder.addDnsServer(server);
                anyDns = true;
            }
            if (!anyDns) {
                builder.addDnsServer("8.8.8.8");
            }"""


def download() -> bytes:
    with urllib.request.urlopen(ARCHIVE, timeout=120) as response:  # noqa: S310
        return response.read()


def extract(payload: bytes) -> None:
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        for member in archive.getmembers():
            archive.extract(member, DEST)


def patch() -> None:
    path = DEST / SERVICE
    text = path.read_text(encoding="utf-8")
    if "startForegroundSafe" not in text:
        anchor = "import android.net.VpnService;"
        text = text.replace(anchor, anchor + "\n" + FOREGROUND_IMPORTS, 1)
        text = text.replace(
            "    @Override\n    public int onStartCommand(Intent intent, int flags, int startId) {",
            FOREGROUND_METHOD
            + "    @Override\n    public int onStartCommand(Intent intent, int flags, int startId) {\n"
            + "        startForegroundSafe();",
            1,
        )
    if DNS_OLD in text:
        text = text.replace(DNS_OLD, DNS_NEW)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    print(f"downloading flutter_v2ray {VERSION}")
    extract(download())
    patch()
    print(f"patched engine: {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
