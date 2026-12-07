import 'dart:io';

import 'package:flutter/material.dart';
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';

/// Servers parsed from the subscription, in failover order, with live TCP
/// delay probes. Tapping a server selects it for the next connection.
class ServersScreen extends StatefulWidget {
  const ServersScreen({super.key, required this.configs, this.current});

  final List<LinkConfig> configs;
  final LinkConfig? current;

  @override
  State<ServersScreen> createState() => _ServersScreenState();
}

class _ServersScreenState extends State<ServersScreen> {
  late final List<LinkConfig> _ordered;
  final Map<int, int?> _delays = {};

  static const Map<String, String> _labels = {
    'reality': 'REALITY',
    'trojan-ws': 'Trojan-WS',
    'hysteria2': 'Hysteria2',
    'shadowsocks': 'Shadowsocks',
    'vless': 'VLESS',
  };

  @override
  void initState() {
    super.initState();
    _ordered = orderForFailover(widget.configs);
    _probeAll();
  }

  /// Measures a direct TCP handshake to the server (mostly the network RTT).
  Future<void> _probeAll() async {
    for (var index = 0; index < _ordered.length; index++) {
      final config = _ordered[index];
      final delay = await _probe(config);
      if (!mounted) return;
      setState(() => _delays[index] = delay);
    }
  }

  Future<int?> _probe(LinkConfig config) async {
    final watch = Stopwatch()..start();
    try {
      final socket = await Socket.connect(
        config.host,
        config.port,
        timeout: const Duration(seconds: 3),
      );
      socket.destroy();
      return watch.elapsedMilliseconds;
    } on Object {
      return -1;
    }
  }

  String _delayText(int? delay) {
    if (delay == null) return '…';
    if (delay < 0) return '—';
    return '$delay ms';
  }

  bool _isCurrent(LinkConfig config) {
    final current = widget.current;
    return current != null &&
        current.host == config.host &&
        current.port == config.port;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.t('servers')),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Проверить задержку',
            onPressed: () {
              setState(_delays.clear);
              _probeAll();
            },
          ),
        ],
      ),
      body: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _ordered.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, index) {
          final config = _ordered[index];
          final delay = _delays[index];
          final color = delay == null
              ? Colors.grey
              : delay < 0
                  ? Colors.grey
                  : delay < 80
                      ? const Color(0xFF22C55E)
                      : delay < 150
                          ? const Color(0xFFF59E0B)
                          : const Color(0xFFDC2626);
          final current = _isCurrent(config);
          return Card(
            shape: current
                ? RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                    side: BorderSide(
                      color: Theme.of(context).colorScheme.primary,
                      width: 2,
                    ),
                  )
                : null,
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: current
                    ? Theme.of(context).colorScheme.primary
                    : null,
                child: Text('${index + 1}'),
              ),
              title: Text(
                config.name.isEmpty ? '${config.host}:${config.port}' : config.name,
                overflow: TextOverflow.ellipsis,
              ),
              subtitle: Text('${config.host}:${config.port}'),
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    _labels[config.core] ?? config.protocol.toUpperCase(),
                    style: Theme.of(context).textTheme.labelMedium,
                  ),
                  Text(_delayText(delay), style: TextStyle(color: color)),
                ],
              ),
              onTap: () => Navigator.of(context).pop(config),
            ),
          );
        },
      ),
    );
  }
}
