import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../l10n.dart';
import '../services/storage.dart';

/// Lets the user keep selected applications outside the VPN tunnel.
class BypassAppsScreen extends StatefulWidget {
  const BypassAppsScreen({super.key});

  @override
  State<BypassAppsScreen> createState() => _BypassAppsScreenState();
}

class _BypassAppsScreenState extends State<BypassAppsScreen> {
  static const MethodChannel _channel = MethodChannel('com.cyberdefency/system');

  List<Map<String, String>> _apps = const [];
  Set<String> _selected = {};
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final saved = await Storage.instance.bypassApps();
    List<Map<String, String>> apps = const [];
    try {
      final raw = await _channel.invokeMethod<List<Object?>>('installedApps');
      apps = (raw ?? const [])
          .whereType<Map<Object?, Object?>>()
          .map((item) => {
                'package': item['package']?.toString() ?? '',
                'label': item['label']?.toString() ?? '',
              })
          .where((item) => item['package']!.isNotEmpty)
          .toList();
    } on PlatformException {
      apps = const [];
    }
    if (!mounted) return;
    setState(() {
      _apps = apps;
      _selected = saved.toSet();
      _loading = false;
    });
  }

  Future<void> _toggle(String package, bool enabled) async {
    setState(() {
      if (enabled) {
        _selected.add(package);
      } else {
        _selected.remove(package);
      }
    });
    await Storage.instance.setBypassApps(_selected.toList());
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.t('per_app'))),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _apps.isEmpty
              ? const Center(child: Text('Нет приложений'))
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: _apps.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 4),
                  itemBuilder: (context, index) {
                    final app = _apps[index];
                    final package = app['package']!;
                    return Card(
                      child: CheckboxListTile(
                        value: _selected.contains(package),
                        onChanged: (value) => _toggle(package, value ?? false),
                        title: Text(app['label']!),
                        subtitle: Text(package),
                      ),
                    );
                  },
                ),
      bottomNavigationBar: Padding(
        padding: const EdgeInsets.all(16),
        child: Text(
          'Отмеченные приложения работают без VPN. Изменения применятся при следующем подключении.',
          style: Theme.of(context).textTheme.bodySmall,
          textAlign: TextAlign.center,
        ),
      ),
    );
  }
}
