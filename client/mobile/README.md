# Мобильные клиенты (Flutter)

Flutter-приложение для Android и iOS, использующее sing-box через плагин и
**то же ядро логики**, что и Windows-клиент: `client/core/*.mjs` перенесены в
Dart (`core/lib/`), покрыты тестами.

## Структура

| Каталог | Назначение |
|---|---|
| `core/` | чистый Dart-пакет: разбор подписок, порядок failover (+15 тестов) |
| `app/` | Flutter-приложение: onboarding, главный экран, серверы, настройки |

## Ядро (проверяется без Flutter)

```bash
cd client/mobile/core
dart pub get
dart test          # 15 тестов: vless/trojan/hysteria2/ss, base64/JSON, failover
```

Портированы 1:1: `subscription.mjs` → `subscription.dart`, `failover.mjs` →
`failover.dart`. Порядок failover тот же: REALITY → Trojan-WS → Hysteria2 →
Shadowsocks → VLESS (стабильная сортировка).

## Приложение

```bash
cd client/mobile/app
flutter pub get
flutter run                 # Android: телефон/эмулятор
flutter build apk           # Android-сборка
```

### Зависимости

- `flutter_sing_box` — движок sing-box; поднимает `VpnService` (Android) и
  Packet Tunnel Provider (iOS). Запасной вариант — `v2ray_box` (совместимый API).
- `flutter_secure_storage` — ссылка подписки (EncryptedSharedPreferences на
  Android, Keychain на iOS).
- `shared_preferences` — UI-настройки.

## Android

Манифест должен содержать (плагин добавляет их автоматически; при кастомном
манифесте — проверить):

```xml
<uses-permission android:name="android.permission.INTERNET"/>
<uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_SPECIAL_USE"/>
```

и сервис с фильтром:

```xml
<service
    android:name="...VpnService"
    android:permission="android.permission.BIND_VPN_SERVICE"
    android:exported="false">
    <intent-filter>
        <action android:name="android.net.VpnService"/>
    </intent-filter>
</service>
```

Android 13+: при первом подключении запрашивается `POST_NOTIFICATIONS`.

## iOS (только на macOS + Xcode)

Сборка и подпись iOS-клиента на Windows невозможны. На маке:

1. `flutter create . --platforms=ios` (дополнить платформенные файлы).
2. Добавить **Network Extension** (Packet Tunnel Provider) как отдельный таргет.
3. Создать **App Group** (например `group.com.cyberdefency.vpn`) и включить его
   в entitlements обоих таргетов.
4. Указать один **Team ID** в подписи обоих таргетов.
5. `NEPacketTunnelProvider` в Extension вызывает sing-box с тем же конфигом
   (`lib/services/vpn_service.dart` — единая точка сборки конфига).
6. Минимальная версия — **iOS 15.0**.

## Ограничения MVP

- Задержка на экране серверов — заглушка `—` (пробинг подключается отдельно).
- Per-app routing — Android-only.
- Сборка проверена только на уровне ядра (dart test); UI собирается на CI
  или на машине с Flutter SDK.
