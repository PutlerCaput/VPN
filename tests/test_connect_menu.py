"""The bot's connect menu: device, then the app (Hiddify), then the link and steps.

Choosing an app sends the subscription link (tap it, or the copy button, to
copy), the install button and the short steps for that app. The link goes only
to its owner in a private chat, only with active access. Only Hiddify is offered,
so every device has exactly one app."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, InlineKeyboardMarkup, Message, User

from handlers.onboarding import (
    SETUP_TEXT,
    app_blocked_text,
    app_guide_text,
    direct_text,
    setup_action,
    start_setup,
)
from keyboards.onboarding import (
    COPY_LIMIT,
    DIRECT_BUTTON,
    client_apps_kb,
    client_guide_kb,
    direct_kb,
    guide_kb,
    setup_kb,
)
from services.connection_guide import (
    AUTO_DIRECT_NOTE,
    AUTO_DIRECT_STEPS,
    CYBERDEFENCY,
    DIRECT_CHECK,
    DIRECT_INTRO,
    GUIDES,
    HIDDIFY,
    HIDDIFY_IOS,
    SINGLE_LINK_STEPS,
    find_app,
)

OWNER = 123456
SUBSCRIPTION = "https://sub.test:8443/sub/abc123token"


def message_for(owner: int, *, chat_type: str = "private") -> Message:
    message = Message(
        message_id=10,
        date=datetime.now(UTC),
        chat=Chat(id=owner, type=chat_type),
        from_user=User(id=999, is_bot=True, first_name="Bot"),
    )
    for name in ("answer", "answer_photo"):
        object.__setattr__(message, name, AsyncMock())
    return message


def callback_for(data: str, message: Message, user_id: int = OWNER) -> CallbackQuery:
    callback = CallbackQuery(
        id="callback",
        chat_instance="instance",
        data=data,
        from_user=User(id=user_id, is_bot=False, first_name="Owner"),
        message=message,
    )
    object.__setattr__(callback, "answer", AsyncMock())
    return callback


def buttons(markup: InlineKeyboardMarkup | None) -> list[Any]:
    assert markup is not None
    return [button for row in markup.inline_keyboard for button in row]


async def active_owner(services: Any, link: str | None = SUBSCRIPTION) -> None:
    await services.db.create_user(OWNER, "owner", None)
    await services.provisioning.accept_offer_and_start_trial(OWNER)
    if link is not None:
        services.provisioning.fresh_config = AsyncMock(return_value=link)


# ---------------------------------------------------------------- the data
def test_each_device_offers_the_apps() -> None:
    assert {d: [a.name for a in g.apps] for d, g in GUIDES.items()} == {
        "android": ["Cyberdefency", "Hiddify"],
        "ios": ["Hiddify"],
        "windows": ["Hiddify"],
        "macos": ["Hiddify"],
        "linux": ["Hiddify"],
    }
    assert {g.title for g in GUIDES.values()} == {
        "Android",
        "iPhone / iPad",
        "Windows",
        "macOS",
        "Linux",
    }


def test_every_app_has_short_numbered_steps_that_start_with_its_install() -> None:
    for guide in GUIDES.values():
        for app in guide.apps:
            lines = app.steps.split("\n")
            assert 4 <= len(lines) <= 6, app.name
            for number, line in enumerate(lines, 1):
                assert line.startswith(f"{number}. "), (app.name, line)
            assert app.name in lines[0]
            assert "Скопируйте ссылку" in lines[1]
            assert len(app.steps) < 900, app.name
            # Text goes out as HTML: nothing in it may look like a tag.
            assert not re.search(r"[<>&]", app.steps + app.note), app.name


def test_install_buttons_go_to_the_developers_own_pages() -> None:
    hosts = {"github.com", "hiddify.com"}
    for guide in GUIDES.values():
        for app in guide.apps:
            assert app.download_url.startswith("https://")
            host = app.download_url.split("/")[2]
            assert host in hosts, app.name


def test_find_app_rejects_stale_buttons() -> None:
    assert find_app("android", "cyberdefency")[1] is CYBERDEFENCY
    found = find_app("android", "hiddify")
    assert found is not None
    assert found[1] is HIDDIFY
    assert find_app("ios", "hiddify")[1] is HIDDIFY_IOS
    # Apps that were taken out: a button from an old message does nothing.
    for device, app in (
        ("android", "v2rayng"),
        ("android", "nekobox"),
        ("ios", "karing"),
        ("ios", "onexray"),
        ("ios", "foxray"),
        ("ios", "v2box"),
        ("windows", "v2rayn"),
        ("windows", "nekoray"),
        ("macos", "onexray"),
        ("macos", "v2box"),
        ("linux", "nekoray"),
        ("linux", "v2rayn"),
    ):
        assert find_app(device, app) is None, (device, app)
    assert find_app("chromeos", "hiddify") is None
    assert find_app("android", "") is None


# ----------------------------------------------------------- the keyboards
def test_the_device_menu_lists_five_devices_and_the_help_buttons() -> None:
    data = [b.callback_data for b in buttons(setup_kb())]
    assert data == [
        "setup:guide:android",
        "setup:guide:ios",
        "setup:guide:windows",
        "setup:guide:macos",
        "setup:guide:linux",
        "setup:killswitch",
        "setup:help",
    ]
    assert "Android" in SETUP_TEXT or "устройство" in SETUP_TEXT


def test_the_app_menu_has_one_button_per_app() -> None:
    for key, guide in GUIDES.items():
        data = [b.callback_data for b in buttons(client_apps_kb(key))]
        assert data[: len(guide.apps)] == [
            f"setup:app:{key}:{a.key}" for a in guide.apps
        ]
        assert data[-2:] == ["setup:choose", "setup:help"]
        assert all(len(d or "") <= 64 for d in data)
    # guide_kb keeps working for a device key too
    assert next(b.callback_data for b in buttons(guide_kb("ios"))) == (
        "setup:app:ios:hiddify"
    )


def test_the_guide_keyboard_copies_installs_and_offers_other_apps() -> None:
    # Android offers two apps, so the "other app" switch is present.
    kb = buttons(client_guide_kb("android", HIDDIFY, SUBSCRIPTION))
    copy = kb[0]
    assert copy.copy_text is not None
    assert copy.copy_text.text == SUBSCRIPTION  # tapping copies the link itself
    install = next(b for b in kb if b.url)
    assert install.text == "Установить Hiddify"
    assert install.url == HIDDIFY.download_url
    callbacks = [b.callback_data for b in kb]
    assert "setup:config" in callbacks  # the QR code and the reset
    assert "setup:guide:android" in callbacks  # two apps: can switch to the other
    assert "setup:choose" in callbacks


def test_a_single_app_has_no_other_app_switch() -> None:
    kb = buttons(client_guide_kb("windows", HIDDIFY, SUBSCRIPTION))
    callbacks = [b.callback_data for b in kb]
    assert "setup:guide:windows" not in callbacks  # one app only: nothing to switch to


def test_a_link_too_long_to_copy_gets_no_copy_button() -> None:
    long_link = "vless://" + "x" * COPY_LIMIT
    kb = buttons(client_guide_kb("android", HIDDIFY, long_link))
    assert all(b.copy_text is None for b in kb)
    assert any(b.url for b in kb)  # the install button stays


def test_without_a_link_there_is_only_the_install_button() -> None:
    kb = buttons(client_guide_kb("android", HIDDIFY, None))
    assert all(b.copy_text is None for b in kb)
    assert "setup:config" not in [b.callback_data for b in kb]
    assert any(b.url == HIDDIFY.download_url for b in kb)


# ------------------------------------------------------------- the messages
def test_the_guide_text_shows_the_link_then_the_steps_for_that_app() -> None:
    device = GUIDES["android"]
    text = app_guide_text(device, HIDDIFY, SUBSCRIPTION)
    assert text.startswith("📱 <b>Android · Hiddify</b>")
    assert f"<code>{SUBSCRIPTION}</code>" in text
    assert text.index(SUBSCRIPTION) < text.index("1. Установите Hiddify")
    assert "никому не передавайте" in text


def test_a_single_server_link_gets_the_clipboard_steps_instead() -> None:
    link = "vless://id@host:443?security=reality&type=tcp#<name>"
    text = app_guide_text(GUIDES["android"], HIDDIFY, link)
    assert "&amp;type=tcp#&lt;name&gt;" in text  # HTML-safe
    assert SINGLE_LINK_STEPS in text
    assert "Профили" in text


def test_the_blocked_text_has_no_link_and_says_why() -> None:
    text = app_blocked_text(GUIDES["ios"], GUIDES["ios"].apps[0], "Нужна оплата.")
    assert "Нужна оплата." in text
    assert "https://" not in text
    assert "как только доступ будет активен" in text


# ------------------------------------------------------------- the handlers
async def test_choosing_a_device_with_one_app_goes_straight_to_its_guide(
    services: Any,
) -> None:
    await active_owner(services)
    message = message_for(OWNER)
    callback = callback_for("setup:guide:windows", message)
    await setup_action(callback, AsyncMock(), services)
    text = message.answer.call_args.args[0]
    markup = message.answer.call_args.kwargs["reply_markup"]
    assert "<b>Windows · Hiddify</b>" in text
    assert SUBSCRIPTION in text  # the link comes with the app
    assert "setup:app:windows:hiddify" not in [b.callback_data for b in buttons(markup)]
    services.provisioning.fresh_config.assert_awaited_once_with(OWNER)


async def test_choosing_android_asks_which_app(services: Any) -> None:
    await active_owner(services)
    message = message_for(OWNER)
    callback = callback_for("setup:guide:android", message)
    await setup_action(callback, AsyncMock(), services)
    text = message.answer.call_args.args[0]
    markup = message.answer.call_args.kwargs["reply_markup"]
    assert "<b>Android</b>" in text
    assert SUBSCRIPTION not in text  # the link comes with the chosen app
    assert [b.callback_data for b in buttons(markup)][:2] == [
        "setup:app:android:cyberdefency",
        "setup:app:android:hiddify",
    ]
    services.provisioning.fresh_config.assert_not_awaited()


async def test_choosing_an_app_sends_the_link_the_steps_and_the_buttons(
    services: Any,
) -> None:
    await active_owner(services)
    message = message_for(OWNER)
    callback = callback_for("setup:app:ios:hiddify", message)
    state = AsyncMock()
    await setup_action(callback, state, services)
    text = message.answer.call_args.args[0]
    markup = message.answer.call_args.kwargs["reply_markup"]
    assert "iPhone / iPad · Hiddify" in text
    assert f"<code>{SUBSCRIPTION}</code>" in text
    assert "Профили" in text
    kb = buttons(markup)
    assert kb[0].copy_text.text == SUBSCRIPTION
    assert any(b.url == HIDDIFY_IOS.download_url for b in kb)
    services.provisioning.fresh_config.assert_awaited_once_with(OWNER)
    state.clear.assert_awaited()
    callback.answer.assert_awaited_once()


async def test_without_access_the_guide_says_so_and_sends_no_link(
    services: Any,
) -> None:
    await services.db.create_user(OWNER, "owner", None)
    await services.db.accept_offer(OWNER)
    await services.db.set_user_status(OWNER, "expired")
    services.provisioning.fresh_config = AsyncMock()
    message = message_for(OWNER)
    await setup_action(
        callback_for("setup:app:android:hiddify", message), AsyncMock(), services
    )
    text = message.answer.call_args.args[0]
    kb = buttons(message.answer.call_args.kwargs["reply_markup"])
    assert "Конфигурация доступна только при активной аренде" in text
    assert "<code>" not in text
    assert all(b.copy_text is None for b in kb)
    assert any(b.url for b in kb)  # the app can be installed meanwhile
    services.provisioning.fresh_config.assert_not_awaited()


async def test_without_the_offer_nothing_is_sent_but_the_request_for_it(
    services: Any,
) -> None:
    await services.db.create_user(OWNER, "owner", None)
    services.provisioning.fresh_config = AsyncMock()
    message = message_for(OWNER)
    await setup_action(
        callback_for("setup:app:android:hiddify", message), AsyncMock(), services
    )
    assert "оферту" in message.answer.call_args.args[0]
    services.provisioning.fresh_config.assert_not_awaited()


@pytest.mark.parametrize(
    "data",
    [
        "setup:app:android:v2rayng",  # an app that was taken out
        "setup:app:android:nekobox",
        "setup:app:ios:karing",
        "setup:app:ios:foxray",
        "setup:app:ios:v2box",
        "setup:app:windows:nekoray",
        "setup:app:chromeos:hiddify",  # a device that is not offered
        "setup:app:android",  # truncated
        "setup:app:android:hiddify:extra",
        "setup:guide:chromeos",
        "setup:guide:amnezia",  # no AmneziaWG server connected
    ],
)
async def test_a_stale_button_changes_nothing(services: Any, data: str) -> None:
    await active_owner(services)
    message = message_for(OWNER)
    callback = callback_for(data, message)
    await setup_action(callback, AsyncMock(), services)
    message.answer.assert_not_awaited()
    services.provisioning.fresh_config.assert_not_awaited()
    assert "/connect" in callback.answer.call_args.args[0]


async def test_the_link_is_never_sent_to_another_user_or_a_group(
    services: Any,
) -> None:
    await active_owner(services)
    private = message_for(OWNER)
    await setup_action(
        callback_for("setup:app:android:hiddify", private, user_id=234567),
        AsyncMock(),
        services,
    )
    private.answer.assert_not_awaited()
    group = message_for(-OWNER, chat_type="group")
    await setup_action(
        callback_for("setup:app:android:hiddify", group), AsyncMock(), services
    )
    group.answer.assert_not_awaited()
    services.provisioning.fresh_config.assert_not_awaited()


async def test_the_connect_command_shows_the_five_devices(services: Any) -> None:
    message = message_for(OWNER)
    await start_setup(message, AsyncMock(), services)
    assert message.answer.call_args.args[0] == SETUP_TEXT
    markup = message.answer.call_args.kwargs["reply_markup"]
    assert [b.text for b in buttons(markup)][:5] == [
        "Android",
        "iPhone / iPad",
        "Windows",
        "macOS",
        "Linux",
    ]


# ------------------------------------------------- Russian sites, directly
def test_every_app_says_how_to_send_russian_sites_directly_and_back() -> None:
    for guide in GUIDES.values():
        for app in guide.apps:
            lines = app.direct.split("\n")
            assert 3 <= len(lines) <= 6, app.key
            for number, line in enumerate(lines, 1):
                assert line.startswith(f"{number}. "), (app.key, line)
            assert app.name in app.direct
            assert lines[-1].startswith(f"{len(lines)}. ")
            # The same text is on the website, whose wording is checked in CI.
            lowered = app.direct.casefold()
            for word in ("обход", "vpn", "proxy", "анонимн"):
                assert word not in lowered, (app.key, word)


def test_the_routing_steps_say_what_goes_direct_and_how_to_check() -> None:
    text = direct_text(GUIDES["android"], HIDDIFY)
    assert text.startswith("🇷🇺 <b>Российские сайты напрямую · Hiddify</b>")
    assert DIRECT_INTRO in text
    assert HIDDIFY.direct in text
    assert DIRECT_CHECK in text
    assert "Шифрование сервиса на прямые соединения не действует" in text
    assert "yandex.ru/internet" in text
    assert "ifconfig.me" in text


def test_the_guide_keyboard_offers_the_russian_sites_steps() -> None:
    for link in (SUBSCRIPTION, None):
        kb = buttons(client_guide_kb("android", HIDDIFY, link))
        direct = [b for b in kb if b.text == DIRECT_BUTTON]
        assert len(direct) == 1
        assert direct[0].callback_data == "setup:direct:android:hiddify"
    for device, guide in GUIDES.items():
        for app in guide.apps:
            data = f"setup:direct:{device}:{app.key}"
            assert len(data.encode()) <= 64


def test_the_routing_steps_lead_back_to_the_app_guide() -> None:
    kb = buttons(direct_kb("android", HIDDIFY))
    assert [b.callback_data for b in kb] == ["setup:app:android:hiddify", "setup:help"]
    assert kb[0].text == "‹ Инструкция Hiddify"


def test_the_device_menu_mentions_russian_sites_directly() -> None:
    assert "Российские сайты можно открывать напрямую" in SETUP_TEXT


async def test_the_routing_steps_need_no_link_and_no_access(
    services: Any,
) -> None:
    services.provisioning.fresh_config = AsyncMock(return_value=SUBSCRIPTION)
    message = message_for(OWNER)
    callback = callback_for("setup:direct:android:hiddify", message)
    state = AsyncMock()
    await setup_action(callback, state, services)
    text = message.answer.call_args.args[0]
    assert "Hiddify" in text
    assert SUBSCRIPTION not in text
    markup = message.answer.call_args.kwargs["reply_markup"]
    assert buttons(markup)[0].callback_data == "setup:app:android:hiddify"
    services.provisioning.fresh_config.assert_not_awaited()
    state.clear.assert_awaited()


@pytest.mark.parametrize(
    "data",
    [
        "setup:direct:ios:foxray",
        "setup:direct:android:v2rayng",
        "setup:direct:android",
        "setup:direct:android:hiddify:extra",
    ],
)
async def test_a_stale_routing_button_changes_nothing(services: Any, data: str) -> None:
    message = message_for(OWNER)
    callback = callback_for(data, message)
    await setup_action(callback, AsyncMock(), services)
    message.answer.assert_not_awaited()
    assert "/connect" in callback.answer.call_args.args[0]


# ------------------------------- the rule arrives with the subscription
def test_with_the_rule_in_the_subscription_hiddify_needs_no_button() -> None:
    kb = buttons(client_guide_kb("android", HIDDIFY, SUBSCRIPTION, auto_direct=True))
    assert DIRECT_BUTTON not in [b.text for b in kb]
    text = app_guide_text(GUIDES["android"], HIDDIFY, SUBSCRIPTION, auto_direct=True)
    assert AUTO_DIRECT_NOTE in text
    # Off by default: the steps stay where they were.
    plain = app_guide_text(GUIDES["android"], HIDDIFY, SUBSCRIPTION)
    assert AUTO_DIRECT_NOTE not in plain


def test_the_routing_page_of_hiddify_says_there_is_nothing_to_do() -> None:
    text = direct_text(GUIDES["android"], HIDDIFY, auto_direct=True)
    assert AUTO_DIRECT_STEPS in text
    assert DIRECT_CHECK in text  # how to see it work stays
