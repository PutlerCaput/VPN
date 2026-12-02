import 'package:test/test.dart';
import 'package:vpn_client_core/failover.dart';
import 'package:vpn_client_core/subscription.dart';

const vless =
    'vless://00000000-0000-4000-8000-000000000001@1.2.3.4:443'
    '?security=reality&sni=www.microsoft.com&pbk=B&sid=0a1b&fp=chrome'
    '&type=tcp&flow=xtls-rprx-vision#NL1';
const trojan =
    'trojan://secret@1.2.3.4:8443?security=tls&type=ws&path=%2Ftrojan#TROJAN';

void main() {
  final configs = orderForFailover(
    [parseLink(vless)!, parseLink(trojan)!],
  );

  test('connect picks the first working config', () async {
    final runner = FailoverRunner(
      configs,
      (config) async => config.core == 'reality',
    );
    final chosen = await runner.connect();
    expect(chosen, isNotNull);
    expect(chosen!.core, 'reality');
    expect(runner.activeIndex, 0);
    expect(runner.attempts, 1);
  });

  test('connect skips failing configs', () async {
    final events = <String>[];
    final runner = FailoverRunner(
      configs,
      (config) async => config.core != 'reality',
      onEvent: (type, config) => events.add('$type:${config?.core}'),
    );
    final chosen = await runner.connect();
    expect(chosen, isNotNull);
    expect(chosen!.core, 'trojan-ws');
    expect(runner.attempts, 2);
    expect(events, ['failed:reality', 'connected:trojan-ws']);
  });

  test('connect tolerates a throwing connectFn', () async {
    final runner = FailoverRunner(configs, (config) async {
      if (config.core == 'reality') throw Exception('boom');
      return true;
    });
    final chosen = await runner.connect();
    expect(chosen!.core, 'trojan-ws');
  });

  test('switchToNext moves past the active config', () async {
    final runner = FailoverRunner(configs, (config) async => true);
    await runner.connect();
    expect(runner.activeIndex, 0);
    final next = await runner.switchToNext();
    expect(next!.core, 'trojan-ws');
    expect(runner.activeIndex, 1);
  });

  test('connect returns null when everything fails', () async {
    final runner = FailoverRunner(configs, (config) async => false);
    expect(await runner.connect(), isNull);
    expect(await runner.switchToNext(), isNull);
    expect(runner.activeIndex, -1);
  });
}
