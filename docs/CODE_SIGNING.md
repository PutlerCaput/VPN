# Подпись кода для Windows-клиента

Цель — убрать предупреждение SmartScreen у `VPN_0.1.0_x64-setup.exe`.

## Варианты

| Вариант | Цена | Требования | Доступность |
|---|---|---|---|
| **SignPath Foundation** (OSS) | **0** | публичный репозиторий, OSS-лицензия, CI, все зависимости OSS | ✅ заявка открыта для проектов из любой страны |
| Azure Artifact Signing (ex-Trusted Signing) | $9.99/мес, 5000 подписей | организации USA/Canada/EU/UK; частные лица USA/Canada | ❌ РФ не входит в список |
| OV/EV сертификат (Sectigo, DigiCert) | $200–500/год | юрлицо/ИП + верификация, HSM/токен | ⚠️ ограничено для РФ |
| Self-signed | 0 | — | ✅ тест pipeline, SmartScreen **не** убирает |

Вывод: единственный бесплатный и доступный путь — **SignPath Foundation**
(сертификат выпускается на SignPath Foundation, подпись выполняется из
GitHub Actions, поэтому личность владельца не раскрывается).

## Почему нас должны принять

SignPath Foundation [требует](https://signpath.org/terms.html): публичный
репозиторий, OSS-лицензия, отсутствие проприетарных компонентов, подпись
только своих проектов. В репозитории добавлены:

- `LICENSE` — MIT;
- весь код клиента, бота и генераторов — открыт;
- единственный бинарный компонент — `sing-box` (MIT) — допустим как System
  Library.

## Шаги получения

1. **Проверить себя** по условиям из `https://signpath.org/terms.html`.
2. **Подать заявку** на `https://signpath.org/apply` (форма: имя человека,
   GitHub-репозиторий, описание проекта, контактный e-mail). Заявку подаёт
   владелец репозитория от своего имени.
3. После одобрения SignPath пришлёт доступ к организации и попросит
   **сначала сделать подпись тестовым сертификатом** (dry run).
4. Настроить в GitHub Actions (токен `SIGNPATH_API_TOKEN` и
   `SIGNPATH_ORGANIZATION_ID` в Secrets):

```yaml
- uses: signpath/github-action-submit-signing-request@v1
  with:
    api-token: ${{ secrets.SIGNPATH_API_TOKEN }}
    organization-id: ${{ secrets.SIGNPATH_ORGANIZATION_ID }}
    project-slug: putlercaput-vpn
    signing-policy-slug: release-signing
    artifact-configuration-slug: nsis-installer
    github-artifact-id: ${{ steps.upload.outputs.artifact-id }}
    wait-for-completion: true
    output-artifact-directory: signed
```

5. Подписывать нужно **установщик** (`VPN_x.y.z_x64-setup.exe`) — SmartScreen
   и UAC проверяют именно его. Подпись вложения `vpn-client.exe` желательна,
   но не обязательна.

## Пока сертификата нет

- Собрать и подписать **self-signed** (только для внутренних тестов):

```powershell
$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=PutlerCaput Test" -CertStoreLocation Cert:\CurrentUser\My
& signtool sign /fd SHA256 /a /sha1 $cert.Thumbprint VPN_0.1.0_x64-setup.exe
```

- SmartScreen это не снимает: пользователь увидит «Неизвестный издатель».

## Ограничения

- SignPath Foundation не подпишет закрытые компоненты: если клиент перестанет
  быть полностью открытым — условие нарушится.
- Подпись не влияет на обнаружение антивирусами: неподписанный VPN-клиент
  частый ложный детект, подпись снижает риск, но не гарантирует.
