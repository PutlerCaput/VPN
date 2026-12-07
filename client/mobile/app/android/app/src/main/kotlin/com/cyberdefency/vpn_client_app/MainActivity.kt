package com.cyberdefency.vpn_client_app

import android.Manifest
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import android.net.VpnService
import androidx.core.content.ContextCompat
import engine.Engine
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    private var pendingPermissionResult: MethodChannel.Result? = null

    override fun onCreate(savedInstanceState: android.os.Bundle?) {
        super.onCreate(savedInstanceState)
        // The foreground VPN notification (with its disconnect action) needs
        // an explicit runtime grant on Android 13+.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTIFICATIONS_REQUEST)
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "com.cyberdefency/system"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                // Android requires an explicit user consent for every VPN app.
                "prepareVpn" -> {
                    val intent = VpnService.prepare(this)
                    if (intent == null) {
                        result.success(true)
                    } else {
                        pendingPermissionResult = result
                        startActivityForResult(intent, VPN_PERMISSION_REQUEST)
                    }
                }
                "startVpn" -> {
                    val config = call.argument<String>("config")
                    if (config.isNullOrEmpty()) {
                        result.error("EMPTY_CONFIG", "config is empty", null)
                        return@setMethodCallHandler
                    }
                    val bypass = call.argument<List<String>>("bypassApps") ?: emptyList()
                    val intent = Intent(this, XrayVpnService::class.java).apply {
                        action = XrayVpnService.ACTION_START
                        putExtra(XrayVpnService.EXTRA_CONFIG, config)
                        putStringArrayListExtra(XrayVpnService.EXTRA_BYPASS, ArrayList(bypass))
                    }
                    ContextCompat.startForegroundService(this, intent)
                    result.success(true)
                }
                "stopVpn" -> {
                    val intent = Intent(this, XrayVpnService::class.java).apply {
                        action = XrayVpnService.ACTION_STOP
                    }
                    startService(intent)
                    result.success(true)
                }
                "vpnStatus" -> result.success(XrayVpnService.running)
                // Cumulative uplink/downlink counters from the core.
                "vpnTraffic" -> {
                    val rawTraffic = try {
                        Engine.traffic()
                    } catch (error: Exception) {
                        "err:exception"
                    }
                    if (rawTraffic.startsWith("err")) {
                        android.util.Log.e("XrayVpnService", "traffic: $rawTraffic")
                    }
                    val counters = rawTraffic.split(",")
                    val uplink = counters.getOrNull(0)?.toLongOrNull() ?: 0L
                    val downlink = counters.getOrNull(1)?.toLongOrNull() ?: 0L
                    result.success(listOf(uplink, downlink))
                }
                // Applications that can be kept outside the tunnel.
                "installedApps" -> result.success(installedApps())
                "openBatterySettings" -> {
                    startActivity(
                        Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
                    )
                    result.success(null)
                }
                "openVpnSettings" -> {
                    startActivity(Intent(android.provider.Settings.ACTION_VPN_SETTINGS))
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }

    /** Launchable apps as {package, label} maps, sorted by label. */
    private fun installedApps(): List<Map<String, String>> {
        val manager = packageManager
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val packages = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
            manager.queryIntentActivities(launcher, PackageManager.ResolveInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            manager.queryIntentActivities(launcher, 0)
        }
        return packages
            .map { info ->
                val appInfo: ApplicationInfo = info.activityInfo.applicationInfo
                mapOf(
                    "package" to appInfo.packageName,
                    "label" to manager.getApplicationLabel(appInfo).toString(),
                )
            }
            .filter { it["package"] != packageName }
            .distinctBy { it["package"] }
            .sortedBy { it["label"]?.lowercase() }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == VPN_PERMISSION_REQUEST) {
            pendingPermissionResult?.success(resultCode == RESULT_OK)
            pendingPermissionResult = null
        }
    }

    companion object {
        private const val VPN_PERMISSION_REQUEST = 0x5647
        private const val NOTIFICATIONS_REQUEST = 0x5648
    }
}
