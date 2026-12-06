package com.cyberdefency.vpn_client_app

import android.content.Intent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "com.cyberdefency/system"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                // Battery exemption: keeps the VPN service alive in background.
                "openBatterySettings" -> {
                    startActivity(
                        Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
                    )
                    result.success(null)
                }
                // System VPN settings: always-on VPN + block connections without
                // VPN (the Android-native kill switch).
                "openVpnSettings" -> {
                    startActivity(Intent(android.provider.Settings.ACTION_VPN_SETTINGS))
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }
}
