import 'package:flutter/material.dart';
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';
import '../services/vpn_service.dart';

/// Servers parsed from the subscription, in failover order, with live delay
/// probes via the Xray engine.
class ServersScreen extends StatefulWidget {
  const ServersScreen({super.key, required this.configs});

  final List<LinkConfig> configs;

  @override
  State<ServersScreen> createState() => _ServersScreenState();
}

class _ServersScreenState extends State<ServersScreen> {
  final VpnService _vpn = VpnService();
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
    _probe();
  }

  Future<void> _probe() async {
    for (var index = 0; index < _ordered.length; index++) {
      final delay = await _vpn.serverDelay(_ordered[index]);
      if (!mounted) return;
      setState(() => _delays[index] = delay);
    }
  }

  @override
  void dispose() {
    _vpn.dispose();
    super.dispose();
  }

  String _delayText(int? delay) {
    if (delay == null) return '…';
    if (delay < 0) return '—';
    return '$delay ms';
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('servers'))),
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
          return Card(
            child: ListTile(
              leading: CircleAvatar(child: Text('${index + 1}')),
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
            ),
          );
        },
      ),
    );
  }
}
