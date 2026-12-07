import 'dart:io';

import 'package:flutter/material.dart';
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';

/// One physical server: several share links may point to the same host:port
/// with different transports, so they are grouped into a single entry.
class ServerGroup {
  ServerGroup(this.host, this.port, this.configs);

  final String host;
  final int port;
  final List<LinkConfig> configs;

  /// Preferred configuration: the first one in failover order.
  LinkConfig get primary => configs.first;

  String get id => '$host:$port';
}

/// Servers from the subscription, grouped by endpoint, with live TCP delay
/// probes. Tapping a server opens its transport variants.
class ServersScreen extends StatefulWidget {
  const ServersScreen({
    super.key,
    required this.configs,
    this.current,
    this.enableProbes = true,
  });

  final List<LinkConfig> configs;
  final LinkConfig? current;

  /// Delay probes are network calls; widget tests switch them off.
  final bool enableProbes;

  @override
  State<ServersScreen> createState() => _ServersScreenState();
}

class _ServersScreenState extends State<ServersScreen> {
  static const Map<String, String> _labels = {
    'reality': 'REALITY',
    'trojan-ws': 'Trojan-WS',
    'hysteria2': 'Hysteria2',
    'shadowsocks': 'Shadowsocks',
    'vless': 'VLESS',
  };

  late final List<ServerGroup> _groups;
  final Map<String, int?> _delays = {};

  @override
  void initState() {
    super.initState();
    _groups = _group(widget.configs);
    if (widget.enableProbes) _probeAll();
  }

  List<ServerGroup> _group(List<LinkConfig> configs) {
    final ordered = orderForFailover(configs);
    final buckets = <String, List<LinkConfig>>{};
    for (final config in ordered) {
      buckets.putIfAbsent('${config.host}:${config.port}', () => []).add(config);
    }
    final groups = buckets.entries
        .map((entry) {
          final first = entry.value.first;
          return ServerGroup(first.host, first.port, entry.value);
        })
        .toList();
    // Endpoints with more transports first, then by failover order.
    groups.sort((a, b) => b.configs.length.compareTo(a.configs.length));
    return groups;
  }

  Future<void> _probeAll() async {
    for (final group in _groups) {
      final delay = await _probe(group);
      if (!mounted) return;
      setState(() => _delays[group.id] = delay);
    }
  }

  Future<int?> _probe(ServerGroup group) async {
    final watch = Stopwatch()..start();
    try {
      final socket = await Socket.connect(
        group.host,
        group.port,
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
    if (delay < 0) return 'недоступен';
    return '$delay ms';
  }

  Color _delayColor(int? delay) {
    if (delay == null || delay < 0) return Colors.grey;
    if (delay < 80) return const Color(0xFF22C55E);
    if (delay < 150) return const Color(0xFFF59E0B);
    return const Color(0xFFDC2626);
  }

  bool _isActive(ServerGroup group) {
    final current = widget.current;
    if (current == null) return false;
    return group.configs.any(
      (config) => config.host == current.host && config.port == current.port,
    );
  }

  String _label(LinkConfig config) =>
      _labels[config.core] ?? config.protocol.toUpperCase();

  Future<void> _openVariants(ServerGroup group) async {
    final picked = await showModalBottomSheet<LinkConfig>(
      context: context,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      '${group.host}:${group.port}',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                  ),
                  Text(
                    '${group.configs.length} вариантов',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
            Flexible(
              child: ListView.builder(
                shrinkWrap: true,
                itemCount: group.configs.length + 1,
                itemBuilder: (context, index) {
                  if (index == 0) {
                    return ListTile(
                      leading: const Icon(Icons.auto_awesome),
                      title: const Text('Автоматически'),
                      subtitle: Text('лучший вариант: ${_label(group.primary)}'),
                      onTap: () => Navigator.of(context).pop(group.primary),
                    );
                  }
                  final config = group.configs[index - 1];
                  return ListTile(
                    leading: CircleAvatar(
                      radius: 16,
                      child: Text('$index'),
                    ),
                    title: Text(_label(config)),
                    subtitle: Text(
                      config.name.isEmpty ? config.host : config.name,
                      overflow: TextOverflow.ellipsis,
                    ),
                    onTap: () => Navigator.of(context).pop(config),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
    if (picked != null && mounted) {
      Navigator.of(context).pop(picked);
    }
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
        itemCount: _groups.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, index) {
          final group = _groups[index];
          final delay = _delays[group.id];
          final active = _isActive(group);
          return Card(
            shape: active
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
                backgroundColor:
                    active ? Theme.of(context).colorScheme.primary : null,
                child: const Icon(Icons.dns_outlined, size: 20),
              ),
              title: Text(group.host, overflow: TextOverflow.ellipsis),
              subtitle: Text(
                '${_label(group.primary)} · ${group.configs.length} вариантов',
              ),
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    _delayText(delay),
                    style: TextStyle(color: _delayColor(delay)),
                  ),
                  if (active)
                    Text(
                      'активен',
                      style: Theme.of(context).textTheme.labelSmall,
                    ),
                ],
              ),
              onTap: () => _openVariants(group),
            ),
          );
        },
      ),
    );
  }
}
