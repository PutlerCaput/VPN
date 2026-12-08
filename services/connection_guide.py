"""Static client instructions. Access credentials never appear in download URLs.

Only Hiddify is offered: the client that matches the panel on the server, so
the subscription carries the routing rules already (Russian sites directly,
the rest through the server) and the steps are the same on every system.
"""

from __future__ import annotations

from dataclasses import dataclass

# Hiddify's own release page. A wrong link in a security product could send a
# buyer to a look-alike, so only the developer's page is offered.
HIDDIFY_URL = "https://github.com/hiddify/hiddify-app/releases"
HIDDIFY_SITE = "https://hiddify.com"

# Russian sites straight through the customer's own provider, the rest through
# the server. Hiddify receives the rule with the subscription, so there is no
# extra step. The words "обход", "VPN" and "proxy" stay out: the same steps are
# on the website, whose wording is checked in CI.
DIRECT_INTRO = (
    "Банки, Госуслуги, маркетплейсы и другие российские сайты будут открываться "
    "напрямую, через вашего обычного провайдера, а остальные — через сервер. "
    "Так российские сайты работают быстрее, а те, что не пускают зарубежные "
    "адреса, открываются как обычно. Шифрование сервиса на прямые соединения "
    "не действует."
)
DIRECT_CHECK = (
    "Проверка: на странице yandex.ru/internet должен быть ваш обычный адрес, "
    "а на ifconfig.me — адрес сервера."
)
# Hiddify applies the Russian-sites rule from the subscription by itself.
AUTO_DIRECT_APPS = frozenset({"hiddify"})
AUTO_DIRECT_NOTE = (
    "🇷🇺 Российские сайты Hiddify открывает напрямую сам: правила приходят "
    "вместе с подпиской, настраивать ничего не нужно."
)
AUTO_DIRECT_STEPS = (
    "1. Ничего настраивать не нужно: правила приходят вместе с подпиской.\n"
    "2. Если подписку добавили раньше, обновите её: профиль → «Обновить» и "
    "выберите сервер заново.\n"
    "3. Чтобы и российские сайты шли через сервер, отключите в Hiddify режим "
    "разделения трафика по регионам."
)


@dataclass(frozen=True, slots=True)
class ClientGuide:
    title: str
    client: str
    download_url: str
    steps: str


@dataclass(frozen=True, slots=True)
class ClientApp:
    """One client app on one device: where to get it and how to add the link."""

    key: str
    name: str
    download_url: str
    steps: str
    note: str = ""
    # Russian sites past the server, with the app's own routing feature.
    direct: str = ""


@dataclass(frozen=True, slots=True)
class DeviceGuide:
    title: str
    apps: tuple[ClientApp, ...]


# The import steps are the same on every system; only the install differs.
_HIDDIFY_STEPS = (
    "2. Скопируйте ссылку выше.\n"
    "3. В Hiddify откройте «Профили» и добавьте новый профиль: нажмите «+», "
    "выберите «Импорт из ссылки» или «Добавить из буфера обмена» и вставьте "
    "ссылку.\n"
    "4. Выберите добавленный профиль и включите подключение переключателем.\n"
    "5. Когда система спросит, разрешите создать защищённое соединение."
)

_APPLE_NOTE = (
    "ℹ️ Если Hiddify нет в вашем магазине приложений, установите его со страницы "
    "разработчика: hiddify.com. Если не получается, напишите в поддержку бота."
)

HIDDIFY = ClientApp(
    "hiddify",
    "Hiddify",
    HIDDIFY_URL,
    "1. Установите Hiddify кнопкой ниже: это официальная страница на GitHub.\n"
    + _HIDDIFY_STEPS,
    direct=AUTO_DIRECT_STEPS,
)
HIDDIFY_IOS = ClientApp(
    "hiddify",
    "Hiddify",
    HIDDIFY_SITE,
    "1. Установите Hiddify кнопкой ниже (страница разработчика) или из вашего "
    "магазина приложений, если приложение там доступно.\n" + _HIDDIFY_STEPS,
    _APPLE_NOTE,
    direct=AUTO_DIRECT_STEPS,
)

GUIDES: dict[str, DeviceGuide] = {
    "android": DeviceGuide("Android", (HIDDIFY,)),
    "ios": DeviceGuide("iPhone / iPad", (HIDDIFY_IOS,)),
    "windows": DeviceGuide("Windows", (HIDDIFY,)),
    "macos": DeviceGuide("macOS", (HIDDIFY,)),
    "linux": DeviceGuide("Linux", (HIDDIFY,)),
}

# For a link that is one server, not a subscription (CONFIG_DELIVERY=single).
SINGLE_LINK_STEPS = (
    "Это ссылка на один сервер, а не подписка. Установите Hiddify кнопкой "
    "ниже, скопируйте ссылку и добавьте её из буфера обмена: «Профили» → «+» → "
    "импорт из буфера обмена. Затем выберите сервер и подключитесь."
)


def direct_is_automatic(app: ClientApp, enabled: bool) -> bool:
    """Hiddify always receives the Russian-sites rule with the subscription."""
    return enabled and app.key == "hiddify"


def find_app(device_key: str, app_key: str) -> tuple[DeviceGuide, ClientApp] | None:
    """The device and the app a menu button names, or None for a stale button."""
    device = GUIDES.get(device_key)
    if device is None:
        return None
    for app in device.apps:
        if app.key == app_key:
            return device, app
    return None


HELP_TEXT = (
    "🛠 <b>Помощь с подключением</b>\n\n"
    "1. Откройте /status: срок доступа должен действовать. "
    "Активная подписка сама по себе не подтверждает соединение на устройстве.\n"
    "2. Убедитесь, что интернет работает без подключения, "
    "а дата и время устройства выставлены автоматически.\n"
    "3. Обновите профиль в клиенте и переподключитесь. "
    "Не включайте одновременно несколько программ для подключения.\n"
    "4. Сравните работу в Wi-Fi и мобильной сети. Если работает только одна "
    "сеть, сообщите это поддержке. Доступность зависит от сети и устройства.\n"
    "5. Если оплата списана, а срок не обновился, не платите повторно. "
    "Передайте поддержке номер заказа и время оплаты; "
    "скриншот не заменяет проверку платежа.\n\n"
    "6. Список серверов и их состояние: /servers. Защита на случай обрыва "
    "соединения — кнопка «🛡 Защита при обрыве» в /connect.\n\n"
    "Для обращения укажите устройство, версию клиента, сеть и текст ошибки. "
    "Закройте на скриншоте ссылку подключения, QR-код и персональные данные. "
    "Пароли и платёжные ключи не присылайте."
)

AMNEZIA_APP_URL = "https://github.com/amnezia-vpn/amnezia-client/releases"

# Shown only when the AmneziaWG server is connected (AWG_ENABLED). AmneziaWG is a
# separate second protocol (offer 3.4.1), not one of the subscription apps above.
AMNEZIA_GUIDE = ClientGuide(
    "AmneziaWG (все системы)",
    "AmneziaWG",
    AMNEZIA_APP_URL,
    "AmneziaWG — второй протокол с маскировкой трафика; у каждого устройства "
    "свой ключ.\n\n"
    "1. Установите приложение AmneziaWG: для Windows, macOS, Linux и Android — из "
    "раздела Releases, для iPhone — из App Store. Клиент с открытым кодом. "
    "Платную подписку разработчика без необходимости не покупайте.\n"
    "2. Нажмите «Получить мою конфигурацию» ниже → «➕ Добавить устройство». "
    "Бот пришлёт файл .conf и QR-код для этого устройства.\n"
    "3. В приложении добавьте подключение из файла или отсканируйте QR-код "
    "с другого экрана.\n"
    "4. Подключитесь и проверьте обычный сайт.\n\n"
    "Если уже пользуетесь AmneziaWG со своим сервером, новое подключение "
    "добавится рядом, старое останется. Раздельное туннелирование (какие "
    "сайты или приложения идут мимо защищённого соединения) настраивается в самом "
    "приложении. Файл подходит и для приложений AmneziaWG и роутеров с поддержкой "
    "AmneziaWG.",
)

# Only steps that exist in the systems/clients themselves; no invented menus.
KILL_SWITCH_TEXT = (
    "🛡 <b>Защита при обрыве соединения</b>\n\n"
    "Если защищённое соединение прервётся, приложения могут продолжить работать "
    "напрямую, без шифрования. Чтобы этого не было:\n\n"
    "<b>Android</b> (встроено в систему): Настройки → Сеть и интернет → раздел "
    "подключений → значок ⚙️ рядом с клиентом → включите «Постоянное подключение» "
    "и «Блокировать подключения без защиты». Названия пунктов могут немного "
    "отличаться у производителей. Пока защита выключена, интернет на телефоне "
    "работать не будет — это и есть защита.\n\n"
    "<b>iPhone / iPad, Windows, macOS, Linux</b>: отдельной системной "
    "блокировки нет. Используйте режим системного подключения в клиенте и, если "
    "клиент предлагает автоподключение или блокировку трафика без защиты, "
    "включите их. Проверить: выключите защиту — обычные сайты должны открываться "
    "только после повторного включения, если блокировка поддерживается.\n\n"
    "Сервис не отключает защиту сам и не управляет вашим устройством удалённо."
)
