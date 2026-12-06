import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_v2ray/flutter_v2ray.dart';
import 'package:path_provider/path_provider.dart';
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
  Timer? _watchdog;

  void _handleStatus(V2RayStatus status) {
    debugPrint('[vpn] state=${status.state} up=${status.uploadSpeed} down=${status.downloadSpeed}');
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

  /// Some OEMs kill the VPN service without reporting back; a watchdog probes
  /// the live tunnel and reconnects when it is gone.
  void _startWatchdog() {
    _watchdog?.cancel();
    _watchdog = Timer.periodic(const Duration(seconds: 30), (_) => _checkAlive());
  }

  Future<void> _checkAlive() async {
    if (!connected || current == null) return;
    try {
      final delay = await _client.getConnectedServerDelay(
        url: 'https://www.gstatic.com/generate_204',
      );
      debugPrint('[vpn] watchdog delay=$delay');
      if (delay < 0) _recover();
    } on Object {
      _recover();
    }
  }

  void _recover() {
    if (!connected || current == null) return;
    connected = false;
    _scheduleReconnect();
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
    _reconnectTimer = Timer(Duration(seconds: 3 * _reconnectAttempts), () async {
      // The native service must be stopped first, otherwise the engine is left
      // in a half-initialised state and the tunnel silently dies.
      try {
        await _client.stopV2Ray();
      } on Object {
        // already stopped
      }
      await connect(config).catchError((Object _) => false);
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
      // tun2socks dials V2rayConfig.LOCAL_SOCKS5_PORT (10808); the parser keeps
      // 1080, so the two never met and every packet was dropped.
      parsed.inbound['port'] = 10808;
      parsed.inbound['listen'] = '127.0.0.1';
      parsed.inbound['sniffing'] = {
        'enabled': true,
        'destOverride': ['http', 'tls'],
      };
      parsed.dns = {
        'servers': [
          // DoH is resolved over TCP inside the tunnel; the native side adds a
          // placeholder DNS address for Android itself.
          'https://1.1.1.1/dns-query',
          'https://8.8.8.8/dns-query',
        ],
      };
      final fullConfig = parsed.getFullConfiguration();
      // Debug aid: dump the effective config into the app's external files dir.
      try {
        final external = await getExternalStorageDirectory();
        if (external != null) {
          File('${external.path}/xray-config.json').writeAsStringSync(fullConfig);
        }
      } on Object {
        // diagnostics only
      }
      await _client.startV2Ray(
        remark: config.name,
        config: fullConfig,
        proxyOnly: false,
      );
    } on Object catch (error) {
      lastError = '$error';
      rethrow;
    }
    debugPrint('[vpn] connected to ${config.name.isEmpty ? config.host : config.name}');
    lastError = null;
    connected = true;
    current = config;
    _reconnectAttempts = 0;
    _startWatchdog();
    return true;
  }

  Future<void> disconnect() async {
    autoReconnect = false;
    _watchdog?.cancel();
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
    _watchdog?.cancel();
    _reconnectTimer?.cancel();
    stats.dispose();
  }
}
