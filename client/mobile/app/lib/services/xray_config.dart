import 'dart:convert';

import 'package:vpn_client_core/subscription.dart';

/// Builds an Xray-core JSON configuration for one parsed share link.
///
/// The native service replaces `inbounds` with a TUN inbound bound to the
/// descriptor created by `VpnService`.
final RegExp _ipv4 = RegExp(r'^\d{1,3}(?:\.\d{1,3}){3}$');

bool _isIpAddress(String value) =>
    _ipv4.hasMatch(value) || value.contains(':') && !value.contains('.');

String buildXrayConfig(LinkConfig config) {
  final stream = <String, dynamic>{
    'network': 'tcp',
    'security': '',
  };

  final transport = (config.params['type'] ?? 'tcp').toLowerCase();
  if (transport == 'tcp') {
    final headerType = (config.params['headerType'] ?? 'none').toLowerCase();
    if (headerType == 'http') {
      stream['tcpSettings'] = {
        'header': {
          'type': 'http',
          'request': {
            'path': [config.params['path'] ?? '/'],
            'headers': {
              'Host': [config.params['host'] ?? config.params['sni'] ?? config.host],
            },
          },
        },
      };
    } else {
      stream['tcpSettings'] = {
        'header': {'type': 'none'},
      };
    }
  } else if (transport == 'ws') {
    stream['network'] = 'ws';
    stream['wsSettings'] = {
      'path': config.params['path'] ?? '/',
      'headers': {
        'Host': config.params['host'] ?? config.params['sni'] ?? config.host,
      },
    };
  } else if (transport == 'grpc') {
    stream['network'] = 'grpc';
    stream['grpcSettings'] = {
      'serviceName': config.params['serviceName'] ?? '',
      'multiMode': (config.params['mode'] ?? '') == 'multigun',
    };
  }

  final security = (config.params['security'] ?? 'none').toLowerCase();
  if (security == 'reality') {
    stream['security'] = 'reality';
    stream['realitySettings'] = {
      'serverName': config.params['sni'] ?? config.host,
      'fingerprint': config.params['fp'] ?? 'chrome',
      'publicKey': config.params['pbk'] ?? '',
      'shortId': config.params['sid'] ?? '',
      'spiderX': config.params['spx'] ?? '',
    };
  } else if (security == 'tls') {
    stream['security'] = 'tls';
    final serverName = config.params['sni'] ?? config.host;
    stream['tlsSettings'] = {
      'serverName': serverName,
      'fingerprint': config.params['fp'] ?? 'chrome',
      // Links that point at a bare IP carry no matching certificate name;
      // Hiddify itself marks them "insecure".
      if (_isIpAddress(serverName)) 'allowInsecure': true,
      if ((config.params['alpn'] ?? '').isNotEmpty)
        'alpn': config.params['alpn']!.split(','),
    };
  }

  final outbound = <String, dynamic>{'tag': 'proxy', 'streamSettings': stream};
  if (config.protocol == 'vless') {
    outbound['protocol'] = 'vless';
    outbound['settings'] = {
      'vnext': [
        {
          'address': config.host,
          'port': config.port,
          'users': [
            {
              'id': config.user,
              'encryption': 'none',
              if ((config.params['flow'] ?? '').isNotEmpty)
                'flow': config.params['flow'],
            },
          ],
        },
      ],
    };
  } else if (config.protocol == 'trojan') {
    outbound['protocol'] = 'trojan';
    outbound['settings'] = {
      'servers': [
        {
          'address': config.host,
          'port': config.port,
          'password': config.user,
        },
      ],
    };
  } else {
    // Unsupported on this engine: keep a blackhole so Xray still starts.
    outbound['protocol'] = 'blackhole';
    outbound.remove('streamSettings');
  }

  return jsonEncode({
    'log': {'loglevel': 'warning'},
    'stats': {},
    'policy': {
      'system': {
        'statsInboundUplink': true,
        'statsInboundDownlink': true,
        'statsOutboundUplink': true,
        'statsOutboundDownlink': true,
      },
    },
    'dns': {
      'servers': [
        // Russian domains resolve through a local resolver so that RU sites are
        // not slowed down by a round trip to the remote DoH.
        {
          'address': '77.88.8.8',
          'domains': ['geosite:category-ru'],
          'skipFallback': true,
        },
        'https://1.1.1.1/dns-query',
        'https://8.8.8.8/dns-query',
      ],
      'queryStrategy': 'UseIPv4',
    },
    'outbounds': [
      outbound,
      {'tag': 'dns-out', 'protocol': 'dns'},
      {'tag': 'direct', 'protocol': 'freedom', 'settings': {'domainStrategy': 'UseIP'}},
      {'tag': 'block', 'protocol': 'blackhole'},
    ],
    'routing': {
      // Russian resources must keep working outside the tunnel: domain and IP
      // rules send them to the direct outbound, everything else goes to VPN.
      'domainStrategy': 'IPIfNonMatch',
      'rules': [
        {'type': 'field', 'protocol': ['dns'], 'outboundTag': 'dns-out'},
        {'type': 'field', 'port': '53', 'outboundTag': 'dns-out'},
        {'type': 'field', 'ip': ['geoip:private'], 'outboundTag': 'direct'},
        // DNS queries for RU domains must not travel through the tunnel.
        {'type': 'field', 'ip': ['77.88.8.8'], 'outboundTag': 'direct'},
        {'type': 'field', 'domain': ['geosite:category-ru'], 'outboundTag': 'direct'},
        {'type': 'field', 'ip': ['geoip:ru'], 'outboundTag': 'direct'},
      ],
    },
  });
}
