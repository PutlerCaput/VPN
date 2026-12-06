import 'package:flutter/services.dart';

/// Native bridges that keep the tunnel alive (battery exemption) and expose
/// the Android-native kill switch (always-on VPN settings).
class SystemBridge {
  SystemBridge._();

  static const MethodChannel _channel = MethodChannel('com.cyberdefency/system');

  static Future<void> openBatterySettings() =>
      _channel.invokeMethod('openBatterySettings');

  static Future<void> openVpnSettings() =>
      _channel.invokeMethod('openVpnSettings');
}
