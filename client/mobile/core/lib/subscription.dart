/// Dart port of `client/core/subscription.mjs`.
///
/// A subscription can be: base64-encoded share links (the common case), plain
/// newline-separated links, or a sing-box JSON config with ``outbounds``.
library;

import 'dart:convert';

const Set<String> shareSchemes = {'vless', 'trojan', 'hysteria2', 'ss'};

const Map<String, int> corePriority = {
  'reality': 0,
  'trojan-ws': 1,
  'hysteria2': 2,
  'shadowsocks': 3,
  'vless': 4,
};

class LinkConfig {
  const LinkConfig({
    required this.protocol,
    required this.core,
    required this.host,
    required this.port,
    required this.user,
    required this.name,
    required this.params,
    required this.raw,
  });

  final String protocol;
  final String core;
  final String host;
  final int port;
  final String user;
  final String name;
  final Map<String, String> params;
  final String raw;

  @override
  String toString() => '$core $host:$port $name';
}

/// Base64 (standard or URL-safe, with or without padding) → UTF-8.
/// Throws [FormatException] when the payload is not valid base64 text.
String base64Decode(String text) {
  final normalised = text.replaceAll(RegExp(r'\s+'), '');
  final padded = normalised.padRight((normalised.length + 3) ~/ 4 * 4, '=');
  try {
    return utf8.decode(base64Url.decode(padded));
  } on Object {
    try {
      return utf8.decode(base64.decode(padded));
    } on Object {
      throw const FormatException('invalid base64');
    }
  }
}

String classify(Map<String, String> params, String protocol) {
  if (params['security'] == 'reality') return 'reality';
  if (params['type'] == 'ws') return 'trojan-ws';
  return protocol;
}

/// Outline-compatible Shadowsocks key: SIP002 or legacy base64 form.
LinkConfig? parseSsLink(String trimmed) {
  final body = trimmed.substring(5);
  final hashIndex = body.indexOf('#');
  final name =
      hashIndex >= 0 ? Uri.decodeComponent(body.substring(hashIndex + 1)) : '';
  final payload = hashIndex >= 0 ? body.substring(0, hashIndex) : body;
  String creds;
  String hostport;
  if (payload.contains('@')) {
    final separator = payload.indexOf('@');
    try {
      creds = base64Decode(payload.substring(0, separator));
    } on FormatException {
      return null;
    }
    hostport = payload.substring(separator + 1);
  } else {
    final String decoded;
    try {
      decoded = base64Decode(payload);
    } on FormatException {
      return null;
    }
    final at = decoded.lastIndexOf('@');
    if (at < 1) return null;
    creds = decoded.substring(0, at);
    hostport = decoded.substring(at + 1);
  }
  final colon = creds.indexOf(':');
  if (colon < 1) return null;
  final method = creds.substring(0, colon);
  final password = creds.substring(colon + 1);
  final portColon = hostport.lastIndexOf(':');
  if (portColon < 1) return null;
  final host = hostport.substring(0, portColon);
  final port = int.tryParse(hostport.substring(portColon + 1)) ?? 8388;
  if (host.isEmpty || port < 1 || port > 65535) return null;
  return LinkConfig(
    protocol: 'ss',
    core: 'shadowsocks',
    host: host,
    port: port,
    user: '',
    name: name,
    params: {'method': method, 'password': password},
    raw: trimmed,
  );
}

/// Parse one share link; returns ``null`` when unsupported or malformed.
LinkConfig? parseLink(String link) {
  final trimmed = link.trim();
  if (trimmed.isEmpty) return null;
  if (trimmed.toLowerCase().startsWith('ss://')) {
    return parseSsLink(trimmed);
  }
  Uri url;
  try {
    url = Uri.parse(trimmed);
  } on FormatException {
    return null;
  }
  final protocol = url.scheme.toLowerCase();
  if (!shareSchemes.contains(protocol)) return null;
  final port = url.hasPort ? url.port : 443;
  if (url.host.isEmpty || port < 1 || port > 65535) return null;
  final params = Map<String, String>.from(url.queryParameters);
  return LinkConfig(
    protocol: protocol,
    core: classify(params, protocol),
    host: url.host,
    port: port,
    user: Uri.decodeComponent(url.userInfo),
    name: Uri.decodeComponent(url.fragment),
    params: params,
    raw: trimmed,
  );
}

/// sing-box JSON: take the supported outbounds.
List<LinkConfig> parseSingboxJson(String text) {
  Object? parsed;
  try {
    parsed = json.decode(text);
  } on FormatException {
    return const [];
  }
  if (parsed is! Map<String, dynamic>) return const [];
  final outbounds = parsed['outbounds'];
  if (outbounds is! List) return const [];
  final configs = <LinkConfig>[];
  for (final outbound in outbounds) {
    if (outbound is! Map<String, dynamic>) continue;
    final type = (outbound['type'] ?? '').toString().toLowerCase();
    if (!shareSchemes.contains(type)) continue;
    final server = (outbound['server'] ?? '').toString();
    final port =
        int.tryParse((outbound['server_port'] ?? 443).toString()) ?? 443;
    final user = type == 'vless'
        ? (outbound['uuid'] ?? '').toString()
        : (outbound['password'] ?? '').toString();
    if (server.isEmpty || user.isEmpty) continue;
    final tls =
        outbound['tls'] is Map<String, dynamic> ? outbound['tls'] as Map<String, dynamic> : const {};
    final reality = tls['reality'] is Map<String, dynamic>
        ? tls['reality'] as Map<String, dynamic>
        : const {};
    final utls = tls['utls'] is Map<String, dynamic>
        ? tls['utls'] as Map<String, dynamic>
        : const {};
    final transport = outbound['transport'] is Map<String, dynamic>
        ? outbound['transport'] as Map<String, dynamic>
        : const {};
    final params = <String, String>{
      if (tls['server_name'] != null) 'sni': tls['server_name'].toString(),
      if (utls['fingerprint'] != null) 'fp': utls['fingerprint'].toString(),
      if (reality['public_key'] != null)
        'pbk': reality['public_key'].toString(),
      if (reality['short_id'] != null) 'sid': reality['short_id'].toString(),
      if (reality['enabled'] == true) 'security': 'reality',
      if (transport['type'] != null) 'type': transport['type'].toString(),
      if (transport['path'] != null) 'path': transport['path'].toString(),
    };
    configs.add(LinkConfig(
      protocol: type,
      core: classify(params, type),
      host: server,
      port: port,
      user: user,
      name: (outbound['tag'] ?? '').toString(),
      params: params,
      raw: json.encode(outbound),
    ));
  }
  return configs;
}

/// Parse a subscription body into configs, deduplicating nothing (failover
/// order decides). An empty result means "nothing supported here".
List<LinkConfig> parseSubscription(String text) {
  final trimmed = text.trim();
  if (trimmed.startsWith('{')) {
    final jsonConfigs = parseSingboxJson(trimmed);
    if (jsonConfigs.isNotEmpty) return jsonConfigs;
  }
  var decoded = text;
  if (!text.contains('://')) {
    try {
      decoded = base64Decode(text);
    } on FormatException {
      decoded = text;
    }
  }
  final configs = <LinkConfig>[];
  for (final line in decoded.split(RegExp(r'[\r\n]+'))) {
    final config = parseLink(line);
    if (config != null) configs.add(config);
  }
  return configs;
}

/// gRPC carries TCP only: UDP DNS cannot pass through it, so such configs are
/// tried after every transport that can forward UDP.
bool udpCapable(LinkConfig config) =>
    (config.params['type'] ?? '').toLowerCase() != 'grpc';

/// Failover order: UDP-capable first (REALITY → Trojan-WS → Hysteria2 →
/// Shadowsocks → VLESS), gRPC tunnels last. Stable for equal ranks.
List<LinkConfig> orderForFailover(List<LinkConfig> configs) {
  final entries = configs.asMap().entries.toList();
  entries.sort((a, b) {
    final udpA = udpCapable(a.value) ? 0 : 1;
    final udpB = udpCapable(b.value) ? 0 : 1;
    if (udpA != udpB) return udpA.compareTo(udpB);
    final diff = (corePriority[a.value.core] ?? 99)
        .compareTo(corePriority[b.value.core] ?? 99);
    return diff != 0 ? diff : a.key.compareTo(b.key);
  });
  return entries.map((entry) => entry.value).toList();
}
