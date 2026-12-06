import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_sing_box/flutter_sing_box.dart';
import 'package:vpn_client_core/subscription.dart';

/// Traffic counters shown on the home screen.
class ConnectionStats {
  const ConnectionStats({
    this.uploadBytes = 0,
    this.downloadBytes = 0,
    this.connectedFor = Duration.zero,
  });

  final int uploadBytes;
  final int downloadBytes;
  final Duration connectedFor;
}

/// Thin wrapper over `flutter_sing_box`: the engine runs the VPN on Android
/// (VPNService) and iOS (Network Extension via App Group). The subscription is
/// imported as a profile in onboarding; here we only start/stop the engine.
class VpnService {
  VpnService() {
    stats = ValueNotifier(const ConnectionStats());
  }

  final FlutterSingBox _engine = FlutterSingBox();

  late final ValueNotifier<ConnectionStats> stats;
  bool connected = false;
  String? lastError;
  LinkConfig? current;
  DateTime? _connectedAt;
  Timer? _ticker;

  Future<bool> connect(LinkConfig config) async {
    try {
      await _engine.init();
      await _engine.startVpn();
    } on Object catch (error) {
      lastError = '$error';
      rethrow;
    }
    lastError = null;
    connected = true;
    current = config;
    _connectedAt = DateTime.now();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => _refresh());
    return true;
  }

  Future<void> disconnect() async {
    await _engine.stopVpn();
    _ticker?.cancel();
    connected = false;
    current = null;
    stats.value = const ConnectionStats();
  }

  Future<void> _refresh() async {
    final since = _connectedAt ?? DateTime.now();
    stats.value = ConnectionStats(connectedFor: DateTime.now().difference(since));
  }

  void dispose() {
    _ticker?.cancel();
    stats.dispose();
  }
}
