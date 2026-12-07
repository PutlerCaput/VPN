import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:http/http.dart' as http;
import 'package:vpn_client_core/subscription.dart';

import 'l10n.dart';
import 'screens/home_screen.dart';
import 'screens/onboarding_screen.dart';
import 'services/storage.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const CyberdefencyApp());
}

class CyberdefencyApp extends StatefulWidget {
  const CyberdefencyApp({super.key});

  @override
  State<CyberdefencyApp> createState() => _CyberdefencyAppState();
}

class _BootData {
  _BootData({
    required this.language,
    required this.hasSubscription,
    required this.configs,
  });

  final String language;
  final bool hasSubscription;
  final List<LinkConfig> configs;
}

class _CyberdefencyAppState extends State<CyberdefencyApp> {
  late final Future<_BootData> _boot = _load();

  Future<_BootData> _load() async {
    final language = await Storage.instance.language();
    final url = await Storage.instance.subscriptionUrl();
    if (url == null || url.isEmpty) {
      return _BootData(
        language: language,
        hasSubscription: false,
        configs: const [],
      );
    }
    var configs = const <LinkConfig>[];
    try {
      final response = await http
          .get(Uri.parse(url), headers: const {'User-Agent': 'Cyberdefency/0.1'})
          .timeout(const Duration(seconds: 25));
      if (response.statusCode == 200) {
        configs = orderForFailover(parseSubscription(response.body));
      }
    } on Object {
      // fall through: onboarding will ask for the link again
    }
    return _BootData(
      language: language,
      hasSubscription: true,
      configs: configs,
    );
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<_BootData>(
      future: _boot,
      builder: (context, snapshot) {
        final boot = snapshot.data;
        final language =
            boot == null || !L10n.supported.contains(boot.language)
                ? 'ru'
                : boot.language;
        final home = boot != null &&
                boot.hasSubscription &&
                boot.configs.isNotEmpty
            ? HomeScreen(configs: boot.configs)
            : const OnboardingScreen();
        return MaterialApp(
          title: 'Cyberdefency',
          debugShowCheckedModeBanner: false,
          theme: buildDarkTheme(),
          darkTheme: buildDarkTheme(),
          themeMode: ThemeMode.dark,
          locale: Locale(language),
          supportedLocales: const [Locale('ru'), Locale('en'), Locale('zh')],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: home,
        );
      },
    );
  }
}
