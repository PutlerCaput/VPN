import 'package:flutter/material.dart';
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';

/// Servers parsed from the subscription, already in failover order. Latency
/// probing is pluggable; the MVP shows a placeholder until the probe lands.
class ServersScreen extends StatelessWidget {
  const ServersScreen({super.key, required this.configs});

  final List<LinkConfig> configs;

  static const Map<String, String> _labels = {
    'reality': 'REALITY',
    'trojan-ws': 'Trojan-WS',
    'hysteria2': 'Hysteria2',
    'shadowsocks': 'Shadowsocks',
    'vless': 'VLESS',
  };

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final ordered = orderForFailover(configs);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('servers'))),
      body: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: ordered.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, index) {
          final config = ordered[index];
          return Card(
            child: ListTile(
              leading: CircleAvatar(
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
                  const Text('—', style: TextStyle(color: Colors.grey)),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
