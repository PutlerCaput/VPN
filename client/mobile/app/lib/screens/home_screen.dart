import 'package:flutter/material.dart';
import 'package:vpn_client_core/failover.dart';
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';
import '../services/vpn_service.dart';
import '../services/system.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../theme.dart';
import 'servers_screen.dart';
import 'settings_screen.dart';

/// Big connect/disconnect button, state, current server and traffic counters.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.configs});

  final List<LinkConfig> configs;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final VpnService _vpn = VpnService();
  late final FailoverRunner _runner;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _runner = FailoverRunner(
      widget.configs,
      (config) => _vpn.connect(config),
      onEvent: (type, config) {
        if (!mounted) return;
        setState(() {});
      },
    );
  }

  Future<void> _toggle() async {
    setState(() => _busy = true);
    try {
      if (_vpn.connected) {
        await _vpn.disconnect();
        _error = null;
      } else {
        final chosen = await _runner.connect();
        if (chosen == null) {
          _error = _vpn.lastError ?? 'Не удалось подключиться ни к одному серверу';
        } else {
          _error = null;
          _maybeShowBatteryHint();
        }
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Lets the user pick a server; a picked one becomes the active connection.
  Future<void> _openServers() async {
    final picked = await Navigator.of(context).push<LinkConfig>(
      MaterialPageRoute(
        builder: (_) => ServersScreen(
          configs: widget.configs,
          current: _vpn.current,
        ),
      ),
    );
    if (picked == null || !mounted) return;
    setState(() => _busy = true);
    try {
      if (_vpn.connected) await _vpn.disconnect();
      await _vpn.connect(picked);
    } on Object catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Не удалось подключиться: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  void dispose() {
    _vpn.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final connected = _vpn.connected;
    final current = _vpn.current;
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.t('app_name')),
        actions: [
          IconButton(
            icon: const Icon(Icons.dns_outlined),
            tooltip: l10n.t('servers'),
            onPressed: _openServers,
          ),
          IconButton(
            icon: const Icon(Icons.settings_outlined),
            tooltip: l10n.t('settings'),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const SettingsScreen()),
            ),
          ),
        ],
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            children: [
              const Spacer(),
              // Big state button.
              InkWell(
                onTap: _busy ? null : _toggle,
                borderRadius: BorderRadius.circular(999),
                child: Container(
                  width: 200,
                  height: 200,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: stateColor(context, connected).withOpacity(0.15),
                    border: Border.all(
                      color: stateColor(context, connected),
                      width: 4,
                    ),
                  ),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(
                        connected ? Icons.power_settings_new : Icons.power_off,
                        size: 56,
                        color: stateColor(context, connected),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        connected ? l10n.t('disconnect') : l10n.t('connect'),
                        style: TextStyle(
                          color: stateColor(context, connected),
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const Spacer(),
              // Status and counters.
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(l10n.t(connected ? 'connected' : 'disconnected')),
                          if (current != null)
                            Flexible(
                              child: Text(
                                current.name.isEmpty
                                    ? '${current.host}:${current.port}'
                                    : current.name,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      ValueListenableBuilder<ConnectionStats>(
                        valueListenable: _vpn.stats,
                        builder: (context, stats, _) => Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${l10n.t('connected_for')}: '
                              '${_format(stats.connectedFor)}',
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '${l10n.t('upload')}: ${_bytes(stats.uploadBytes)}'
                              ' · '
                              '${l10n.t('download')}: ${_bytes(stats.downloadBytes)}',
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '↑ ${_bytes(stats.uploadSpeed)}/s'
                              ' ↓ ${_bytes(stats.downloadSpeed)}/s',
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
              const SizedBox(height: 24),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _maybeShowBatteryHint() async {
    final prefs = await SharedPreferences.getInstance();
    if (prefs.getBool('battery_hint_shown') ?? false) return;
    await prefs.setBool('battery_hint_shown', true);
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Фоновая работа'),
        content: const Text(
          'Чтобы VPN не отключался системой, разрешите приложению работу без '
          'ограничений батареи.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Позже'),
          ),
          FilledButton(
            onPressed: () {
              Navigator.of(context).pop();
              SystemBridge.openBatterySettings();
            },
            child: const Text('Разрешить'),
          ),
        ],
      ),
    );
  }

  static String _format(Duration duration) {
    final hours = duration.inHours;
    final minutes = duration.inMinutes % 60;
    final seconds = duration.inSeconds % 60;
    return '${hours.toString().padLeft(2, '0')}:'
        '${minutes.toString().padLeft(2, '0')}:'
        '${seconds.toString().padLeft(2, '0')}';
  }

  static String _bytes(int value) {
    if (value < 1024) return '$value B';
    if (value < 1024 * 1024) return '${(value / 1024).toStringAsFixed(0)} KB';
    return '${(value / 1024 / 1024).toStringAsFixed(1)} MB';
  }
}
