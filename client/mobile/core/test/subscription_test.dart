import 'dart:convert';

import 'package:test/test.dart';
import 'package:vpn_client_core/subscription.dart';

const vless =
    'vless://00000000-0000-4000-8000-000000000001@1.2.3.4:443'
    '?security=reality&sni=www.microsoft.com&pbk=B&sid=0a1b&fp=chrome'
    '&type=tcp&flow=xtls-rprx-vision#NL1';
const trojan =
    'trojan://secret@1.2.3.4:8443?security=tls&type=ws&path=%2Ftrojan#TROJAN';
const hy2 =
    'hysteria2://secret@1.2.3.4:443/?sni=www.microsoft.com&obfs=salamander#HY2';

void main() {
  test('parseLink parses a REALITY vless link', () {
    final config = parseLink(vless);
    expect(config, isNotNull);
    expect(config!.protocol, 'vless');
    expect(config.core, 'reality');
    expect(config.host, '1.2.3.4');
    expect(config.port, 443);
    expect(config.user, '00000000-0000-4000-8000-000000000001');
    expect(config.params['sni'], 'www.microsoft.com');
    expect(config.params['flow'], 'xtls-rprx-vision');
    expect(config.name, 'NL1');
  });

  test('parseLink parses a Trojan-WS link', () {
    final config = parseLink(trojan);
    expect(config, isNotNull);
    expect(config!.core, 'trojan-ws');
    expect(config.host, '1.2.3.4');
    expect(config.port, 8443);
    expect(config.params['path'], '/trojan');
  });

  test('parseLink parses a Hysteria2 link', () {
    final config = parseLink(hy2);
    expect(config, isNotNull);
    expect(config!.core, 'hysteria2');
    expect(config.user, 'secret');
    expect(config.params['obfs'], 'salamander');
  });

  test('parseLink parses Outline SIP002 ss:// keys', () {
    final userinfo = base64Url.encode(utf8.encode('aes-256-gcm:secret'));
    final config = parseLink('ss://$userinfo@1.2.3.4:8388#Outline');
    expect(config, isNotNull);
    expect(config!.core, 'shadowsocks');
    expect(config.host, '1.2.3.4');
    expect(config.port, 8388);
    expect(config.params['method'], 'aes-256-gcm');
    expect(config.params['password'], 'secret');
    expect(config.name, 'Outline');
  });

  test('parseLink parses legacy ss:// keys', () {
    final body = base64.encode(utf8.encode('aes-256-gcm:pw@1.2.3.4:8388'));
    final config = parseLink('ss://$body#Legacy');
    expect(config, isNotNull);
    expect(config!.core, 'shadowsocks');
    expect(config.params['password'], 'pw');
  });

  test('parseLink rejects malformed ss:// keys', () {
    expect(parseLink('ss://not-base64'), isNull);
    expect(parseLink('ss://'), isNull);
  });

  test('parseSubscription decodes base64 link lists', () {
    final payload = base64.encode(utf8.encode([vless, trojan, hy2].join('\n')));
    final configs = parseSubscription(payload);
    expect(configs.length, 3);
    expect(configs.map((c) => c.core), containsAll(['reality', 'trojan-ws', 'hysteria2']));
  });

  test('parseSubscription accepts plain link lists', () {
    final configs = parseSubscription([vless, trojan].join('\n'));
    expect(configs.length, 2);
  });

  test('parseSubscription reads sing-box JSON outbounds', () {
    final json = jsonEncode({
      'outbounds': [
        {
          'type': 'vless',
          'server': '1.2.3.4',
          'server_port': 443,
          'uuid': '00000000-0000-4000-8000-000000000001',
          'tls': {
            'enabled': true,
            'server_name': 'www.microsoft.com',
            'reality': {
              'enabled': true,
              'public_key': 'B',
              'short_id': '0a1b',
            },
          },
        },
      ],
    });
    final configs = parseSubscription(json);
    expect(configs.length, 1);
    expect(configs.single.core, 'reality');
    expect(configs.single.params['pbk'], 'B');
  });

  test('placeholder links with fake SNI are dropped', () {
    final link = 'trojan://pass@15.53--2026.12.07.time:1553'
        '?sni=fake_ip_for_sub_link&security=tls#Expiring';
    expect(parseLink(link), isNull);
  });

  test('orderForFailover puts REALITY first and keeps stable order', () {
    final configs = [
      parseLink(hy2)!,
      parseLink(vless)!,
      parseLink(trojan)!,
    ];
    final ordered = orderForFailover(configs);
    expect(
      ordered.map((c) => c.core).toList(),
      ['reality', 'trojan-ws', 'hysteria2'],
    );
  });
}
