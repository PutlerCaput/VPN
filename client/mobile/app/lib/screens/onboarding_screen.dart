import 'package:flutter/material.dart';
import 'package:flutter_sing_box/flutter_sing_box.dart';
import 'package:http/http.dart' as http;
import 'package:vpn_client_core/subscription.dart';

import '../l10n.dart';
import '../services/storage.dart';
import 'home_screen.dart';

/// One screen: paste the Hiddify subscription link, verify, load servers.
class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  final TextEditingController _controller = TextEditingController();
  bool _busy = false;
  String? _error;

  Future<void> _load() async {
    final url = _controller.text.trim();
    if (url.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final response = await http
          .get(Uri.parse(url), headers: const {'User-Agent': 'Cyberdefency/0.1'})
          .timeout(const Duration(seconds: 30));
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}');
      }
      final configs = orderForFailover(parseSubscription(response.body));
      if (configs.isEmpty) {
        setState(() {
          _error = context.l10n.t('invalid_subscription');
          _busy = false;
        });
        return;
      }
      await Storage.instance.saveSubscriptionUrl(url);
      // Hand the subscription to the sing-box engine as a profile as well;
      // failure here must not block the app: our own core parsed it already.
      try {
        final profile = await ProfileService().importProfile(
          subscribeLink: Uri.parse(url),
          name: 'default',
          userAgent: 'Cyberdefency/0.1',
        );
        // Without selecting the profile sing-box starts with an empty config.
        ProfileStorage().setSelectedProfile(profile.id);
      } on Object catch (error) {
        if (!mounted) return;
        setState(() {
          _error = 'Профиль не импортирован: $error';
          _busy = false;
        });
        return;
      }
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => HomeScreen(configs: configs)),
      );
    } on Object catch (error) {
      setState(() {
        _error = error.toString();
        _busy = false;
      });
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Spacer(),
              const Text('🔒', textAlign: TextAlign.center, style: TextStyle(fontSize: 56)),
              const SizedBox(height: 16),
              Text(
                l10n.t('app_name'),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
              ),
              const SizedBox(height: 32),
              TextField(
                controller: _controller,
                keyboardType: TextInputType.url,
                autocorrect: false,
                decoration: InputDecoration(
                  hintText: l10n.t('subscription_hint'),
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: _busy ? null : _load,
                child: Text(
                  _busy ? l10n.t('loading_subscription') : l10n.t('load'),
                ),
              ),
              const Spacer(),
            ],
          ),
        ),
      ),
    );
  }
}
