import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Subscription URL lives in the secure store; UI settings in preferences.
class Storage {
  Storage._();

  static final Storage instance = Storage._();
  static const _keySubscription = 'subscription_url';

  final FlutterSecureStorage _secure = const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
  );

  Future<bool> hasSubscription() async {
    return (await subscriptionUrl())?.isNotEmpty ?? false;
  }

  Future<String?> subscriptionUrl() => _secure.read(key: _keySubscription);

  Future<void> saveSubscriptionUrl(String url) =>
      _secure.write(key: _keySubscription, value: url);

  Future<void> clearSubscriptionUrl() => _secure.delete(key: _keySubscription);

  static const _keyLanguage = 'language';
  static const _keyKillSwitch = 'kill_switch';

  Future<String> language() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_keyLanguage) ?? 'ru';
  }

  Future<void> setLanguage(String value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyLanguage, value);
  }

  Future<bool> killSwitch() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(_keyKillSwitch) ?? false;
  }

  Future<void> setKillSwitch(bool value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_keyKillSwitch, value);
  }

  static const _keyBypassApps = 'bypass_apps';

  /// Applications that must stay outside the tunnel (package names).
  Future<List<String>> bypassApps() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getStringList(_keyBypassApps) ?? const [];
  }

  Future<void> setBypassApps(List<String> packages) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setStringList(_keyBypassApps, packages);
  }
}
