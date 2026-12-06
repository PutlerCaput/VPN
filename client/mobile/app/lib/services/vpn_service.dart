import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_v2ray/flutter_v2ray.dart';
import 'package:vpn_client_core/subscription.dart';

/// Live counters from the engine (V2RayStatus).
class ConnectionStats {
  const ConnectionStats({
    this.uploadBytes = 0,
    this.downloadBytes = 0,
    this.uploadSpeed = 0,
    this.downloadSpeed = 0,
    this.connectedFor = Duration.zero,
  });

  final int uploadBytes;
  final int downloadBytes;
  final int uploadSpeed;
  final int downloadSpeed;
  final Duration connectedFor;
}

/// Drives the VPN through `flutter_v2ray` (Xray core): VPN mode with tun2socks,
/// share-link parsing, live traffic counters and automatic reconnect.
class VpnService {
  VpnService() {
    stats = ValueNotifier(const ConnectionStats());
    _client = FlutterV2ray(onStatusChanged: _handleStatus);
  }

  late final FlutterV2ray _client;

  late final ValueNotifier<ConnectionStats> stats;
  bool connected = false;
  bool autoReconnect = true;
  String? lastError;
  LinkConfig? current;
  int _reconnectAttempts = 0;
  Timer? _reconnectTimer;

  void _handleStatus(V2RayStatus status) {
    stats.value = ConnectionStats(
      uploadBytes: status.upload,
      downloadBytes: status.download,
      uploadSpeed: status.uploadSpeed,
      downloadSpeed: status.downloadSpeed,
      connectedFor: _parseDuration(status.duration),
    );
    if (status.state == 'DISCONNECTED' && connected) {
      connected = false;
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (!autoReconnect || current == null) return;
    if (_reconnectAttempts >= 3) {
      _reconnectAttempts = 0;
      return;
    }
    _reconnectAttempts++;
    final config = current!;
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(Duration(seconds: 2 * _reconnectAttempts), () {
      connect(config).catchError((Object _) {});
    });
  }

  static Duration _parseDuration(String value) {
    final parts = value.split(':');
    if (parts.length != 3) return Duration.zero;
    return Duration(
      hours: int.tryParse(parts[0]) ?? 0,
      minutes: int.tryParse(parts[1]) ?? 0,
      seconds: int.tryParse(parts[2]) ?? 0,
    );
  }

  Future<bool> connect(LinkConfig config) async {
    try {
      await _client.initializeV2Ray();
      if (!await _client.requestPermission()) {
        lastError = 'VPN-разрешение не выдано';
        return false;
      }
      final parsed = FlutterV2ray.parseFromURL(config.raw);
      // The plugin disables sniffing: without it Xray cannot answer DNS from
      // the tunnel, and UDP DNS cannot cross a gRPC transport. DoH is used so
      // the engine resolves over TCP inside the tunnel.
      parsed.inbound['sniffing'] = {
        'enabled': true,
        'destOverride': ['http', 'tls'],
      };
      parsed.dns = {
        'servers': ['https://1.1.1.1/dns-query', 'https://8.8.8.8/dns-query'],
      };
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
    _reconnectAttempts = 0;
    return true;
  }

  Future<void> disconnect() async {
    autoReconnect = false;
    _reconnectTimer?.cancel();
    await _client.stopV2Ray();
    connected = false;
    current = null;
    stats.value = const ConnectionStats();
    autoReconnect = true;
  }

  /// Round-trip delay for a parsed link; -1 when unreachable.
  Future<int> serverDelay(LinkConfig config) async {
    try {
      await _client.initializeV2Ray();
      final parsed = FlutterV2ray.parseFromURL(config.raw);
      final delay = await _client.getServerDelay(
        config: parsed.getFullConfiguration(),
        url: 'https://www.gstatic.com/generate_204',
      );
      return delay;
    } on Object {
      return -1;
    }
  }

  void dispose() {
    _reconnectTimer?.cancel();
    stats.dispose();
  }
}
