import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_v2ray/flutter_v2ray.dart';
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

/// Drives the VPN through `flutter_v2ray` (Xray core): VPN mode with tun2socks,
/// share-link parsing and per-server delay probing.
class VpnService {
  VpnService({ValueChanged<V2RayStatus>? onStatus}) {
    stats = ValueNotifier(const ConnectionStats());
    _client = FlutterV2ray(onStatusChanged: onStatus ?? _handleStatus);
  }

  late final FlutterV2ray _client;

  late final ValueNotifier<ConnectionStats> stats;
  bool connected = false;
  String? lastError;
  LinkConfig? current;
  DateTime? _connectedAt;
  Timer? _ticker;

  void _handleStatus(V2RayStatus status) {
    if (status.state == 'DISCONNECTED') {
      connected = false;
      _ticker?.cancel();
      stats.value = const ConnectionStats();
    }
  }

  Future<bool> connect(LinkConfig config) async {
    try {
      await _client.initializeV2Ray();
      if (!await _client.requestPermission()) {
        lastError = 'VPN-разрешение не выдано';
        return false;
      }
      final parsed = FlutterV2ray.parseFromURL(config.raw);
      await _client.startV2Ray(
        remark: config.name,
        config: parsed.getFullConfiguration(),
        proxyOnly: false,
      );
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
    await _client.stopV2Ray();
    _ticker?.cancel();
    connected = false;
    current = null;
    stats.value = const ConnectionStats();
  }

  /// Round-trip delay for a parsed link; -1 when unreachable.
  Future<int> serverDelay(LinkConfig config) async {
    try {
      await _client.initializeV2Ray();
      final parsed = FlutterV2ray.parseFromURL(config.raw);
      final delay = await _client.getServerDelay(config: parsed.getFullConfiguration());
      return (delay ?? -1).toInt();
    } on Object {
      return -1;
    }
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
