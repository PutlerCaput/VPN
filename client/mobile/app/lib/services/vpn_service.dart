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

/// Thin wrapper over `flutter_sing_box`: builds a sing-box client config from a
/// parsed link and drives the platform VPN (Android VPNService, iOS Network
/// Extension through the App Group).
class VpnService {
  VpnService() {
    stats = ValueNotifier(const ConnectionStats());
    _init();
  }

  late final ValueNotifier<ConnectionStats> stats;
  bool connected = false;
  LinkConfig? current;
  DateTime? _connectedAt;
  Timer? _ticker;

  Future<void> _init() async {
    await FlutterSingBox.initCore();
  }

  Future<bool> connect(LinkConfig config) async {
    await FlutterSingBox.startCommand(VpnServiceRequest(
      config: _clientJson(config),
    ));
    connected = true;
    current = config;
    _connectedAt = DateTime.now();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => _refresh());
    return true;
  }

  Future<void> disconnect() async {
    await FlutterSingBox.stopCommand();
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

  /// Minimal sing-box client config for one outbound. REALITY/gRPC links from
  /// Hiddify carry `type=grpc&serviceName=…` and are passed through verbatim.
  String _clientJson(LinkConfig config) {
    final tls = <String, dynamic>{
      'enabled': true,
      'server_name': config.params['sni'] ?? config.host,
      'utls': {
        'enabled': true,
        'fingerprint': config.params['fp'] ?? 'chrome',
      },
    };
    if (config.core == 'reality') {
      tls['reality'] = {
        'enabled': true,
        'public_key': config.params['pbk'],
        'short_id': config.params['sid'],
      };
    }
    final transport = switch (config.params['type']) {
      'grpc' => {
          'type': 'grpc',
          'service_name': config.params['serviceName'] ?? '',
        },
      'ws' => {
          'type': 'ws',
          'path': config.params['path'] ?? '/',
          if (config.params['host'] != null)
            'headers': {'Host': config.params['host']},
        },
      _ => null,
    };
    final outbound = <String, dynamic>{
      'type': config.protocol,
      'tag': 'vpn',
      'server': config.host,
      'server_port': config.port,
      'tls': tls,
      if (transport != null) 'transport': transport,
    };
    if (config.protocol == 'vless') {
      outbound['uuid'] = config.user;
      if (config.params['flow'] != null) outbound['flow'] = config.params['flow'];
    } else {
      outbound['password'] = config.user;
    }
    return '{'
        '"log":{"level":"warn"},'
        '"inbounds":[{"type":"tun","tag":"tun-in","address":["172.19.0.1/30"],'
        '"auto_route":true,"strict_route":true}],'
        '"outbounds":[${_json(outbound)},{"type":"direct","tag":"direct"}],'
        '"route":{"rules":[{"outbound":"direct","protocol":"dns"}],'
        '"final":"vpn"},'
        '"dns":{"servers":[{"address":"1.1.1.1","tag":"remote"},{"address":"77.88.8.8","tag":"local"}],"final":"remote"}'
        '}';
  }

  String _json(Map<String, dynamic> value) {
    final buffer = StringBuffer();
    buffer.write('{');
    var first = true;
    value.forEach((key, item) {
      if (!first) buffer.write(',');
      first = false;
      buffer.write('"$key":');
      if (item is Map<String, dynamic>) {
        buffer.write(_json(item));
      } else if (item is String) {
        buffer.write('"${item.replaceAll('"', r'\"')}"');
      } else {
        buffer.write(item);
      }
    });
    buffer.write('}');
    return buffer.toString();
  }
}
