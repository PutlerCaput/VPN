import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_sing_box/flutter_sing_box.dart';
import 'package:path_provider/path_provider.dart';
import 'package:vpn_client_core/subscription.dart';

import 'storage.dart';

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

/// Drives the sing-box engine (`flutter_sing_box`).
///
/// The engine reads its configuration from `<dir>/using_config.json`, where the
/// directory comes from the plugin's MMKV store. Configs produced by panels are
/// written for older sing-box releases (legacy inbound fields, removed DNS
/// server syntax), so this class builds a current config itself.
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

  /// The engine refuses to start without a selected profile, so one is imported
  /// from the stored subscription when missing.
  Future<void> _ensureProfile() async {
    final storage = ProfileStorage();
    if (storage.getSelectedProfile() != null) return;
    final url = await Storage.instance.subscriptionUrl();
    if (url == null || url.isEmpty) return;
    await ProfileService().importProfile(
      subscribeLink: Uri.parse(url),
      name: 'default',
      userAgent: 'Cyberdefency/0.1',
    );
  }

  /// Writes our own config and points the engine at it.
  Future<void> _installConfig(LinkConfig config) async {
    final documents = await getApplicationDocumentsDirectory();
    final directory = Directory('${documents.path}/vpn');
    directory.createSync(recursive: true);
    File('${directory.path}/using_config.json')
        .writeAsStringSync(_clientConfig(config));
    ProfileStorage().setUsingConfig(directory.path);
  }

  String _migrate(String content) {
    Object? decoded;
    try {
      decoded = jsonDecode(content);
    } on FormatException {
      return content;
    }
    if (decoded is! Map<String, dynamic>) return content;
    final inbounds = decoded['inbounds'];
    if (inbounds is List) {
      for (final inbound in inbounds) {
        if (inbound is Map<String, dynamic>) {
          inbound.remove('sniff');
          inbound.remove('sniff_override_destination');
          inbound.remove('sniff_timeout');
          inbound.remove('domain_strategy');
        }
      }
    }
    return jsonEncode(decoded);
  }

  Future<bool> connect(LinkConfig config) async {
    try {
      await _ensureProfile();
      await _installConfig(config);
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

  /// Minimal sing-box 1.13 config: TUN inbound, one masked outbound, DNS that
  /// resolves through the tunnel.
  String _clientConfig(LinkConfig config) {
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
    final outbound = <String, dynamic>{
      'type': config.protocol,
      'tag': 'proxy',
      'server': config.host,
      'server_port': config.port,
      'tls': tls,
    };
    final transport = switch (config.params['type']) {
      'grpc' => {
          'type': 'grpc',
          'service_name': config.params['serviceName'] ?? '',
        },
      'ws' => {
          'type': 'ws',
          'path': config.params['path'] ?? '/',
        },
      _ => null,
    };
    if (transport != null) outbound['transport'] = transport;
    if (config.protocol == 'vless') {
      outbound['uuid'] = config.user;
      if (config.params['flow'] != null) outbound['flow'] = config.params['flow'];
    } else {
      outbound['password'] = config.user;
    }
    // Mirrors assets/configs/singbox_config_template.json: the Android engine
    // needs the `platform` block inside the tun inbound and a local resolver.
    return jsonEncode({
      'log': {'level': 'warn'},
      'dns': {
        'servers': [
          {'tag': 'system', 'type': 'local'},
        ],
        'final': 'system',
        'strategy': 'prefer_ipv4',
      },
      'inbounds': [
        {
          'tag': 'tun',
          'type': 'tun',
          'address': ['172.19.0.1/30', 'fdfe:dcba:9876::1/126'],
          'mtu': 1280,
          'stack': 'gvisor',
          'auto_route': true,
          'strict_route': true,
          'platform': {
            'http_proxy': {'enabled': false, 'server': '127.0.0.1', 'server_port': 0},
          },
        },
        {
          'tag': 'mixed',
          'type': 'mixed',
          'listen': '127.0.0.1',
          'listen_port': 8890,
        },
      ],
      'outbounds': [
        outbound,
        {'type': 'direct', 'tag': 'direct'},
      ],
      'route': {
        'default_domain_resolver': {'server': 'system'},
        'rules': [
          {'action': 'sniff', 'timeout': '300ms'},
          {'protocol': 'dns', 'action': 'hijack-dns'},
        ],
        'final': 'proxy',
        'auto_detect_interface': true,
      },
    });
  }
}
