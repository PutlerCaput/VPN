import 'package:flutter/material.dart';

import 'screens/home_screen.dart';
import 'screens/onboarding_screen.dart';
import 'services/storage.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const CyberdefencyApp());
}

class CyberdefencyApp extends StatelessWidget {
  const CyberdefencyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<bool>(
      future: Storage.instance.hasSubscription(),
      builder: (context, snapshot) {
        final hasSubscription = snapshot.data ?? false;
        return MaterialApp(
          title: 'Cyberdefency',
          debugShowCheckedModeBanner: false,
          theme: buildDarkTheme(),
          darkTheme: buildDarkTheme(),
          themeMode: ThemeMode.dark,
          home: hasSubscription ? const HomeScreen() : const OnboardingScreen(),
        );
      },
    );
  }
}
