package com.cyberdefency.vpn_client_app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.app.PendingIntent
import android.content.Intent
import android.net.VpnService
import android.os.Build
import android.os.ParcelFileDescriptor
import android.util.Log
import androidx.core.app.NotificationCompat
import engine.Engine
import org.json.JSONArray
import org.json.JSONObject

/**
 * Own VPN service: creates the TUN interface through VpnService and hands its
 * file descriptor directly to Xray-core (gomobile). No helper process and no
 * inter-process FD transfer, which is what kept breaking before.
 */
class XrayVpnService : VpnService() {

    companion object {
        const val ACTION_START = "com.cyberdefency.vpn.START"
        const val ACTION_STOP = "com.cyberdefency.vpn.STOP"
        const val EXTRA_CONFIG = "config"
        const val EXTRA_BYPASS = "bypassApps"
        private const val TAG = "XrayVpnService"
        private const val NOTIFICATION_ID = 9911
        private const val CHANNEL_ID = "cyberdefency_vpn"

        @Volatile
        var running: Boolean = false
            private set
    }

    private var tunInterface: ParcelFileDescriptor? = null

    /** Lifecycle journal that survives the process, for diagnosing stops. */
    private fun journal(message: String) {
        Log.i(TAG, message)
        try {
            val dir = getExternalFilesDir(null) ?: return
            val file = java.io.File(dir, "service.log")
            if (file.length() > 256 * 1024) file.delete()
            file.appendText(
                "${java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())} $message\n"
            )
        } catch (_: Exception) {
        }
    }


    override fun onCreate() {
        super.onCreate()
        journal("onCreate")
        startForegroundSafe()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> {
                journal("ACTION_START")
                val config = intent.getStringExtra(EXTRA_CONFIG)
                val bypass = intent.getStringArrayListExtra(EXTRA_BYPASS) ?: arrayListOf()
                if (config.isNullOrEmpty()) {
                    journal("empty config -> stopSelf")
                    stopSelf()
                    return START_NOT_STICKY
                }
                // Xray start loads geo databases and parses the config: doing
                // that on the main thread caused ANR and frozen input.
                Thread({
                    if (startTunnel(config, bypass)) {
                        journal("startTunnel ok, bypass=${bypass.size}")
                    } else {
                        journal("startTunnel failed -> stopSelf")
                        stopSelf()
                    }
                }, "vpn-start").start()
            }
            ACTION_STOP -> {
                journal("ACTION_STOP")
                stopTunnel()
                return START_NOT_STICKY
            }
            else -> {
                journal("ACTION other -> stopSelf")
                stopSelf()
                return START_NOT_STICKY
            }
        }
        return START_STICKY
    }

    private fun startTunnel(configJson: String, bypassApps: List<String>): Boolean {
        return try {
            stopCore()
            val builder = Builder()
                .setSession("Cyberdefency")
                .setMtu(1400)
                .addAddress("172.19.0.1", 30)
                .addAddress("fd00::1", 64)
                .addRoute("0.0.0.0", 0)
                .addRoute("::", 0)
                // RU resolver: answered directly (routing rule sends 77.88.8.8 to direct).
                .addDnsServer("77.88.8.8")
                .setBlocking(true)
            // Keep our own traffic (and Xray's dial to the server) outside the
            // tunnel, otherwise the connection loops into itself.
            try {
                builder.addDisallowedApplication(packageName)
                // Applications chosen by the user stay outside the tunnel.
                for (pkg in bypassApps) {
                    if (pkg == packageName) continue
                    try {
                        builder.addDisallowedApplication(pkg)
                    } catch (error: Exception) {
                        Log.w(TAG, "cannot bypass $pkg", error)
                    }
                }
            } catch (_: Exception) {
            }
            val pfd = builder.establish() ?: throw IllegalStateException("establish() returned null")
            tunInterface = pfd
            try {
                java.io.File(getExternalFilesDir(null), "config.json").writeText(configJson)
            } catch (_: Exception) {
            }
            Engine.start(injectTun(configJson), pfd.fd, geoAssetDir())
            running = true
            journal("tunnel started fd=${pfd.fd}")
            true
        } catch (error: Exception) {
            journal("startTunnel exception: $error")
            Log.e(TAG, "startTunnel failed", error)
            stopCore()
            false
        }
    }

    /**
     * Replaces inbounds with the TUN inbound. Xray's Android driver takes the
     * descriptor from XRAY_TUN_FD (set inside the Go wrapper), so the settings
     * only carry the MTU.
     */
    private fun injectTun(configJson: String): String {
        val root = JSONObject(configJson)
        val tun = JSONObject()
            .put("protocol", "tun")
            .put("tag", "tun-in")
            .put("settings", JSONObject().put("name", "xray0").put("MTU", 1400))
        root.put("inbounds", JSONArray().put(tun))
        return root.toString()
    }


    /** Xray reads geoip.dat / geosite.dat from this directory. */
    private fun geoAssetDir(): String {
        val dir = java.io.File(filesDir, "geo")
        val geoip = java.io.File(dir, "geoip.dat")
        val geosite = java.io.File(dir, "geosite.dat")
        if (!geoip.exists() || !geosite.exists()) {
            dir.mkdirs()
            copyAsset("geo/geoip.dat", geoip)
            copyAsset("geo/geosite.dat", geosite)
            journal("geo assets copied")
        }
        return dir.absolutePath
    }

    private fun copyAsset(assetPath: String, target: java.io.File) {
        try {
            assets.open(assetPath).use { input ->
                target.outputStream().use { output -> input.copyTo(output) }
            }
        } catch (error: Exception) {
            journal("cannot copy $assetPath: $error")
        }
    }

    private fun stopCore() {
        try {
            Engine.stop()
        } catch (error: Exception) {
            Log.w(TAG, "Engine.stop failed", error)
        }
        try {
            tunInterface?.close()
        } catch (_: Exception) {
        }
        tunInterface = null
        running = false
    }

    private fun stopTunnel() {
        journal("stopTunnel")
        stopCore()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun startForegroundSafe() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && manager != null) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "VPN", NotificationManager.IMPORTANCE_LOW),
            )
        }
        val stopIntent = Intent(this, XrayVpnService::class.java).apply {
            action = ACTION_STOP
        }
        val stopPending = PendingIntent.getService(
            this,
            1,
            stopIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val notification: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("Cyberdefency")
            .setContentText("Соединение защищено")
            .setSmallIcon(android.R.drawable.ic_lock_lock)
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .setOngoing(true)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Отключить", stopPending)
            .build()
        // Android 14+ requires the service type at startForeground; without it
        // the call throws and the system raises an ANR ("did not then call
        // Service.startForeground()").
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED,
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    override fun onRevoke() {
        journal("onRevoke (permission revoked)")
        stopTunnel()
        super.onRevoke()
    }

    override fun onDestroy() {
        journal("onDestroy")
        stopCore()
        super.onDestroy()
    }
}
