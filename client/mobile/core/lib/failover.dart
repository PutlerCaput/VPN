/// Dart port of `client/core/failover.mjs`.
///
/// Walks the ordered configs and connects through the first one whose
/// ``connectFn`` succeeds; failures fire an event and move to the next.
library;

import 'subscription.dart';

typedef ConnectFn = Future<bool> Function(LinkConfig config);
typedef EventFn = void Function(String type, LinkConfig? config);

class FailoverRunner {
  FailoverRunner(this.configs, this.connectFn, {this.onEvent});

  final List<LinkConfig> configs;
  final ConnectFn connectFn;
  final EventFn? onEvent;

  int activeIndex = -1;
  int attempts = 0;

  LinkConfig? get current =>
      activeIndex >= 0 && activeIndex < configs.length
          ? configs[activeIndex]
          : null;

  Future<bool> _tryConnect(LinkConfig config) async {
    try {
      return await connectFn(config);
    } on Object {
      return false;
    }
  }

  /// Connect to the first working config; returns it, or ``null``.
  Future<LinkConfig?> connect() async {
    for (var index = 0; index < configs.length; index++) {
      attempts++;
      final config = configs[index];
      final ok = await _tryConnect(config);
      if (ok) {
        activeIndex = index;
        onEvent?.call('connected', config);
        return config;
      }
      onEvent?.call('failed', config);
    }
    activeIndex = -1;
    return null;
  }

  /// Try the next config after the active one; wraps around nothing.
  Future<LinkConfig?> switchToNext() async {
    if (activeIndex < 0) return connect();
    for (var index = activeIndex + 1; index < configs.length; index++) {
      attempts++;
      final config = configs[index];
      final ok = await _tryConnect(config);
      if (ok) {
        activeIndex = index;
        onEvent?.call('connected', config);
        return config;
      }
      onEvent?.call('failed', config);
    }
    activeIndex = -1;
    return null;
  }
}
