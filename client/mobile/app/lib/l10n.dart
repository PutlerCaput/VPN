import 'package:flutter/material.dart';

/// Minimal in-app localization (ru/en/zh) without codegen.
class L10n {
  L10n(this.language) {
    _values = switch (language) {
      'en' => _en,
      'zh' => _zh,
      _ => _ru,
    };
  }

  final String language;
  late final Map<String, String> _values;

  String t(String key) => _values[key] ?? key;

  static const supported = ['ru', 'en', 'zh'];

  static const Map<String, String> _ru = {
    'app_name': 'Cyberdefency',
    'subscription_hint': 'Вставьте ссылку подписки',
    'load': 'Проверить и загрузить',
    'invalid_subscription': 'Подписка не содержит поддерживаемых серверов',
    'connect': 'Подключиться',
    'disconnect': 'Отключиться',
    'connected': 'Подключено',
    'disconnected': 'Отключено',
    'current_server': 'Текущий сервер',
    'servers': 'Серверы',
    'settings': 'Настройки',
    'language': 'Язык',
    'kill_switch': 'Kill switch',
    'per_app': 'Разделение по приложениям',
    'theme': 'Тема',
    'dark': 'Тёмная',
    'upload': 'Отправлено',
    'download': 'Получено',
    'connected_for': 'Время подключения',
    'loading_subscription': 'Загрузка подписки…',
  };

  static const Map<String, String> _en = {
    'app_name': 'Cyberdefency',
    'subscription_hint': 'Paste the subscription link',
    'load': 'Verify and load',
    'invalid_subscription': 'The subscription has no supported servers',
    'connect': 'Connect',
    'disconnect': 'Disconnect',
    'connected': 'Connected',
    'disconnected': 'Disconnected',
    'current_server': 'Current server',
    'servers': 'Servers',
    'settings': 'Settings',
    'language': 'Language',
    'kill_switch': 'Kill switch',
    'per_app': 'Per-app routing',
    'theme': 'Theme',
    'dark': 'Dark',
    'upload': 'Upload',
    'download': 'Download',
    'connected_for': 'Connected for',
    'loading_subscription': 'Loading subscription…',
  };

  static const Map<String, String> _zh = {
    'app_name': 'Cyberdefency',
    'subscription_hint': '粘贴订阅链接',
    'load': '验证并加载',
    'invalid_subscription': '订阅中没有受支持的服务器',
    'connect': '连接',
    'disconnect': '断开',
    'connected': '已连接',
    'disconnected': '已断开',
    'current_server': '当前服务器',
    'servers': '服务器',
    'settings': '设置',
    'language': '语言',
    'kill_switch': 'Kill switch',
    'per_app': '按应用分流',
    'theme': '主题',
    'dark': '深色',
    'upload': '上传',
    'download': '下载',
    'connected_for': '连接时长',
    'loading_subscription': '正在加载订阅…',
  };
}

extension L10nX on BuildContext {
  L10n get l10n => L10n.of(this);
}

extension L10nStatic on L10n {
  static L10n of(BuildContext context) =>
      Localizations.of<L10n>(context, L10n) ??
      L10n('ru');
}

class L10nDelegate extends LocalizationsDelegate<L10n> {
  const L10nDelegate();

  @override
  bool isSupported(Locale locale) =>
      L10n.supported.contains(locale.languageCode);

  @override
  Future<L10n> load(Locale locale) async => L10n(locale.languageCode);

  @override
  bool shouldReload(L10nDelegate old) => false;
}
