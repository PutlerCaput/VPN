import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:vpn_client_core/subscription.dart';

import 'storage.dart';
import 'xray_config.dart';

/// Traffic counters shown on the home screen.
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

/// Drives the in-app VPN service: Xray-core runs inside `XrayVpnService` and
/// receives the TUN descriptor directly, so there is no helper process.
class VpnService {
  VpnService() {
    stats = ValueNotifier(const ConnectionStats());
  }

  static const MethodChannel _channel = MethodChannel('com.cyberdefency/system');

  late final ValueNotifier<ConnectionStats> stats;
  bool connected = false;
  bool autoReconnect = true;
  String? lastError;
  LinkConfig? current;
  DateTime? _connectedAt;
  Timer? _ticker;
  Timer? _watchdog;
  Timer? _reconnectTimer;
  int _reconnectAttempts = 0;

  Future<bool> _prepare() async {
    try {
      return await _channel.invokeMethod<bool>('prepareVpn') ?? false;
    } on PlatformException catch (error) {
      lastError = error.message ?? error.code;
      return false;
    }
  }

  Future<bool> connect(LinkConfig config) async {
    if (!await _prepare()) {
      lastError = 'VPN-разрешение не выдано';
      return false;
    }
    final bypass = await Storage.instance.bypassApps();
    try {
      await _channel.invokeMethod('startVpn', {
        'config': buildXrayConfig(config),
        'bypassApps': bypass,
      });
    } on Object catch (error) {
      lastError = '$error';
      rethrow;
    }
    debugPrint('[vpn] started ${config.core} ${config.host}:${config.port}');
    lastError = null;
    connected = true;
    current = config;
    _connectedAt = DateTime.now();
    _reconnectAttempts = 0;
    _ticker?.cancel();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => _tick());
    _watchdog?.cancel();
    _watchdog = Timer.periodic(const Duration(seconds: 10), (_) => _watch());
    return true;
  }

  Future<void> disconnect() async {
    debugPrint('[vpn] disconnect requested');
    autoReconnect = false;
    _reconnectTimer?.cancel();
    _ticker?.cancel();
    await _channel.invokeMethod('stopVpn');
    connected = false;
    current = null;
    stats.value = const ConnectionStats();
    autoReconnect = true;
  }

  /// Native service liveness (watchdog calls this).
  Future<bool> isRunning() async {
    try {
      return await _channel.invokeMethod<bool>('vpnStatus') ?? false;
    } on PlatformException {
      return false;
    }
  }

  int _lastUp = 0;
  int _lastDown = 0;

  Future<void> _tick() async {
    if (!connected) return;
    final since = _connectedAt ?? DateTime.now();
    var up = _lastUp;
    var down = _lastDown;
    try {
      final counters = await _channel.invokeMethod<List<Object?>>('vpnTraffic');
      if (counters != null && counters.length == 2) {
        final newUp = (counters[0] as num?)?.toInt() ?? up;
        final newDown = (counters[1] as num?)?.toInt() ?? down;
        final upSpeed = newUp >= up ? newUp - up : 0;
        final downSpeed = newDown >= down ? newDown - down : 0;
        up = newUp;
        down = newDown;
        stats.value = ConnectionStats(
          uploadBytes: up,
          downloadBytes: down,
          uploadSpeed: upSpeed,
          downloadSpeed: downSpeed,
          connectedFor: DateTime.now().difference(since),
        );
        _lastUp = up;
        _lastDown = down;
        debugPrint('[vpn] traffic up=$up down=$down');
        return;
      }
    } on PlatformException {
      // fall through to the time-only update
    }
    stats.value = ConnectionStats(connectedFor: DateTime.now().difference(since));
  }

  /// Watchdog: the native service is the single source of truth.
  Future<void> _watch() async {
    if (!connected) return;
    final running = await isRunning();
    debugPrint('[vpn] watchdog running=$running');
    if (!running) _scheduleReconnect();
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
      await _channel.invokeMethod('stopVpn');
      await connect(config).catchError((Object _) => false);
    });
  }

  void dispose() {
    _ticker?.cancel();
    _watchdog?.cancel();
    _reconnectTimer?.cancel();
    stats.dispose();
  }
}
