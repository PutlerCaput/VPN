import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:vpn_client_app/l10n.dart';
import 'package:vpn_client_app/screens/onboarding_screen.dart';
import 'package:vpn_client_app/screens/servers_screen.dart';
import 'package:vpn_client_core/subscription.dart';

void main() {
  testWidgets('onboarding screen renders', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: OnboardingScreen()));
    await tester.pump();
    expect(find.text('Cyberdefency'), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget);
  });

  testWidgets('onboarding renders with Russian locale delegates', (tester) async {
    // Regression: without flutter_localizations MaterialLocalizations is null
    // for ru/zh and TextField throws "Null check operator used on a null value".
    await tester.pumpWidget(
      const MaterialApp(
        locale: Locale('ru'),
        supportedLocales: [Locale('ru'), Locale('en'), Locale('zh')],
        localizationsDelegates: [
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: OnboardingScreen(),
      ),
    );
    await tester.pump();
    expect(find.byType(TextField), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('servers screen renders parsed configs', (tester) async {
    final configs = orderForFailover([
      parseLink(
        'vless://00000000-0000-4000-8000-000000000001@1.2.3.4:443'
        '?security=reality&sni=www.yandex.ru&pbk=B&sid=0a1b&fp=chrome'
        '&type=grpc&serviceName=svc#NL1',
      )!,
      parseLink('trojan://secret@1.2.3.4:8443?security=tls&type=ws#TROJAN')!,
    ]);
    await tester.pumpWidget(
      MaterialApp(home: ServersScreen(configs: configs, enableProbes: false)),
    );
    await tester.pump();
    // Links are grouped by endpoint: two ports of the same host render as two rows.
    expect(find.text('1.2.3.4'), findsNWidgets(2));
    expect(find.textContaining('REALITY'), findsOneWidget);
  });

  test('l10n fallback returns russian strings', () {
    expect(L10n('ru').t('connect'), 'Подключиться');
    expect(L10n('en').t('connect'), 'Connect');
    expect(L10n('zh').t('connect'), '连接');
    expect(L10n('xx').t('connect'), 'Подключиться');
  });

  test('preferences are available in tests', () async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getKeys(), isEmpty);
  });
}
