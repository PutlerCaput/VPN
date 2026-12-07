package com.cyberdefency.vpn_client_app

import android.content.Intent
import android.net.VpnService
import android.os.Build
import androidx.core.content.ContextCompat
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    private var pendingPermissionResult: MethodChannel.Result? = null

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
                    val intent = Intent(this, XrayVpnService::class.java).apply {
                        action = XrayVpnService.ACTION_START
                        putExtra(XrayVpnService.EXTRA_CONFIG, config)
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

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == VPN_PERMISSION_REQUEST) {
            pendingPermissionResult?.success(resultCode == RESULT_OK)
            pendingPermissionResult = null
        }
    }

    companion object {
        private const val VPN_PERMISSION_REQUEST = 0x5647
    }
}
