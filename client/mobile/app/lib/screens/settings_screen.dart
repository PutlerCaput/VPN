import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../l10n.dart';
import '../services/system.dart';
import 'bypass_apps_screen.dart';
import '../services/storage.dart';

/// Language, kill switch, per-app routing (Android only), theme (dark only).
class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  String _language = 'ru';
  bool _killSwitch = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final storage = Storage.instance;
    final language = await storage.language();
    final killSwitch = await storage.killSwitch();
    if (!mounted) return;
    setState(() {
      _language = language;
      _killSwitch = killSwitch;
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('settings'))),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: ListTile(
              leading: const Icon(Icons.language),
              title: Text(l10n.t('language')),
              trailing: DropdownButton<String>(
                value: _language,
                onChanged: (value) async {
                  if (value == null) return;
                  await Storage.instance.setLanguage(value);
                  setState(() => _language = value);
                },
                items: const [
                  DropdownMenuItem(value: 'ru', child: Text('Русский')),
                  DropdownMenuItem(value: 'en', child: Text('English')),
                  DropdownMenuItem(value: 'zh', child: Text('中文')),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: SwitchListTile(
              secondary: const Icon(Icons.security),
              title: Text(l10n.t('kill_switch')),
              subtitle: const Text('Блокировать трафик при обрыве туннеля'),
              value: _killSwitch,
              onChanged: (value) async {
                await Storage.instance.setKillSwitch(value);
                setState(() => _killSwitch = value);
                if (value) {
                  // Android-native kill switch: always-on VPN + lockdown.
                  await SystemBridge.openVpnSettings();
                }
              },
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.apps),
              title: Text(l10n.t('per_app')),
              subtitle: const Text('Приложения, работающие без VPN'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => const BypassAppsScreen()),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.bug_report_outlined),
              title: const Text('Диагностика'),
              subtitle: const Text('Сохранить снимок сети и журнала в файл'),
              trailing: const Icon(Icons.download_outlined),
              onTap: () async {
                try {
                  final path = await SystemBridge.exportDiagnostics();
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('Сохранено: $path')),
                  );
                } on Object catch (error) {
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('Ошибка: $error')),
                  );
                }
              },
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.palette),
              title: Text(l10n.t('theme')),
              trailing: Text(l10n.t('dark')),
            ),
          ),
        ],
      ),
    );
  }
}
