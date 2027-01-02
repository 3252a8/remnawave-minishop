import ast
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram import Dispatcher
from aiogram.exceptions import TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage

from bot.app.factories.runtime import RuntimeBootstrap
from bot.main_bot import (
    _run_telegram_startup_step,
    _telegram_network_error_detail,
    configure_telegram_webhook,
    on_startup_configured,
    run_bot,
)
from bot.services.settings_override_service import apply_overrides
from config.settings import Settings


def test_backend_startup_does_not_run_panel_sync_inline():
    source = Path("backend/bot/main_bot.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    forbidden_imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "bot.handlers.admin.sync_admin"
    ]
    forbidden_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "perform_sync"
    ]

    assert forbidden_imports == []
    assert forbidden_calls == []


def test_worker_starts_backup_task_without_enabled_guard():
    source = Path("backend/main_worker.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    guarded_backup_tasks = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Attribute)
        and node.test.attr == "BACKUP_ENABLED"
    ]

    assert "BackupWorker" in source
    assert guarded_backup_tasks == []


def test_telegram_webhook_configuration_is_deferred_until_site_start():
    main_source = Path("backend/bot/main_bot.py").read_text(encoding="utf-8")
    web_source = Path("backend/bot/app/web/web_server.py").read_text(encoding="utf-8")
    tree = ast.parse(main_source)
    startup_node = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "on_startup_configured"
    )

    startup_set_webhook_calls = [
        node
        for node in ast.walk(startup_node)
        if isinstance(node, ast.Attribute) and node.attr == "set_webhook"
    ]

    assert startup_set_webhook_calls == []
    assert "after_webhooks_started=_after_webhooks_started" in main_source
    assert web_source.index("await site.start()") < web_source.index(
        "await after_webhooks_started()"
    )


def test_telegram_startup_clears_legacy_command_scopes_before_setting_commands():
    source = Path("backend/bot/main_bot.py").read_text(encoding="utf-8")

    assert "ָםעונפויס" not in source
    assert "await sync_telegram_bot_commands(bot, settings)" in source


def test_telegram_startup_hides_tg_command_from_public_scopes_when_bot_menu_disabled():
    class FakeBot:
        def __init__(self):
            self.deleted = []
            self.set_calls = []

        async def delete_my_commands(self, *, scope, language_code=None):
            self.deleted.append(
                (type(scope).__name__, getattr(scope, "chat_id", None), language_code)
            )

        async def set_my_commands(self, commands, *, scope, language_code=None):
            self.set_calls.append((type(scope).__name__, list(commands), scope, language_code))

    settings = SimpleNamespace(
        SUBSCRIPTION_MINI_APP_URL="",
        TELEGRAM_CHAT_MENU_MODE="keep",
        DEFAULT_LANGUAGE="ru",
        START_COMMAND_DESCRIPTION=None,
        TELEGRAM_BOT_MENU_DISABLED=True,
        ADMIN_IDS=[42],
    )
    dispatcher = {
        "bot_instance": FakeBot(),
        "settings": settings,
        "i18n_instance": SimpleNamespace(gettext=lambda *_args, **_kwargs: "Account"),
    }

    with patch("bot.main_bot.init_queue_manager", return_value=object()):
        asyncio.run(on_startup_configured(dispatcher))

    public_calls = dispatcher["bot_instance"].set_calls[:2]

    assert [
        (scope_name, [cmd.command for cmd in commands])
        for scope_name, commands, _, _ in public_calls
    ] == [
        ("BotCommandScopeDefault", ["start"]),
        ("BotCommandScopeAllPrivateChats", ["start"]),
    ]
    assert len(dispatcher["bot_instance"].set_calls) == 6
    assert all(
        [cmd.command for cmd in commands] == ["start"]
        for _, commands, _, _ in dispatcher["bot_instance"].set_calls
    )
    assert any(
        scope_name == "BotCommandScopeChat" and chat_id == 42
        for scope_name, chat_id, _ in dispatcher["bot_instance"].deleted
    )


@pytest.mark.parametrize(
    ("overrides", "expected_button"),
    [
        ({}, None),
        ({"TELEGRAM_CHAT_MENU_MODE": "commands"}, {"type": "commands"}),
        (
            {
                "TELEGRAM_CHAT_MENU_MODE": "web_app",
                "TELEGRAM_CHAT_MENU_TEXT": "Open account",
                "TELEGRAM_CHAT_MENU_URL": "https://menu.example.com/account",
            },
            {
                "type": "web_app",
                "text": "Open account",
                "web_app": {"url": "https://menu.example.com/account"},
            },
        ),
    ],
)
def test_telegram_chat_menu_uses_saved_settings_on_every_start(overrides, expected_button):
    bot = SimpleNamespace(set_chat_menu_button=AsyncMock())
    for _ in range(2):
        settings = Settings(_env_file=None, SUBSCRIPTION_MINI_APP_URL="https://app.example.com/")
        assert apply_overrides(settings, overrides) == len(overrides)
        dispatcher = {"bot_instance": bot, "settings": settings}

        with (
            patch("bot.main_bot.init_queue_manager", return_value=object()),
            patch("bot.main_bot.sync_telegram_bot_commands", new_callable=AsyncMock),
        ):
            asyncio.run(on_startup_configured(dispatcher))

    if expected_button is None:
        bot.set_chat_menu_button.assert_not_awaited()
    else:
        assert bot.set_chat_menu_button.await_count == 2
        for call in bot.set_chat_menu_button.await_args_list:
            assert set(call.kwargs) == {"menu_button"}
            assert (
                call.kwargs["menu_button"].model_dump(mode="json", exclude_none=True)
                == expected_button
            )


def test_telegram_startup_network_error_retries_until_success_without_traceback(caplog):
    calls = []

    async def failing_step():
        calls.append("try")
        if len(calls) >= 3:
            return
        try:
            raise OSError("Temporary failure in name resolution")
        except OSError as exc:
            raise TelegramNetworkError(
                method=object(),
                message="ClientConnectorDNSError: Cannot connect to host api.telegram.org:443",
            ) from exc

    with caplog.at_level(logging.INFO):
        result = asyncio.run(
            _run_telegram_startup_step(
                "registering mini app menu button",
                failing_step,
                "unexpected",
                retry_delay_seconds=0,
            )
        )

    assert result is True
    assert calls == ["try", "try", "try"]
    assert "Telegram network error while registering mini app menu button" in caplog.text
    assert (
        "Telegram step succeeded while registering mini app menu button on attempt 3" in caplog.text
    )
    assert "api.telegram.org" in caplog.text
    assert "Temporary failure in name resolution" in caplog.text
    assert "Traceback" not in caplog.text


def test_telegram_network_error_detail_redacts_socks5_credentials():
    password = "network-error-password"
    proxy_url = f"socks5://proxy-user:{password}@proxy.example.com:1080"
    try:
        raise OSError(f"Cannot connect through {proxy_url}")
    except OSError as cause:
        error = TelegramNetworkError(
            method=object(),
            message=f"Proxy connection failed: {proxy_url}",
        )
        error.__cause__ = cause

    detail = _telegram_network_error_detail(error)

    assert password not in detail
    assert proxy_url not in detail
    assert "socks5://***:***@proxy.example.com:1080" in detail


def test_webhook_configuration_uses_proxy_backed_bot_without_changing_inbound_url(
    monkeypatch,
):
    proxy_session = object()

    class FakeWebhookInfo:
        def __init__(self, url: str):
            self.url = url

        def model_dump_json(self, **_kwargs) -> str:
            return f'{{"url":"{self.url}"}}'

    class FakeBot:
        def __init__(self):
            self.session = proxy_session
            self.get_calls = 0
            self.set_calls = []

        async def get_webhook_info(self):
            self.get_calls += 1
            url = "" if self.get_calls == 1 else "https://bot.example.test/tg/webhook"
            return FakeWebhookInfo(url)

        async def set_webhook(self, **kwargs):
            self.set_calls.append(kwargs)
            return True

    bot = FakeBot()
    settings = SimpleNamespace(
        WEBHOOK_BASE_URL="https://bot.example.test",
        telegram_webhook_path="/tg/webhook",
        WEBHOOK_SECRET_TOKEN="webhook-secret",
        BOT_TOKEN="123456:test-token",
    )
    dispatcher = SimpleNamespace(resolve_used_update_types=lambda: ["message"])
    monkeypatch.setattr("bot.main_bot.get_dispatcher_bot", lambda _dispatcher: bot)
    monkeypatch.setattr("bot.main_bot.get_dispatcher_settings", lambda _dispatcher: settings)

    asyncio.run(configure_telegram_webhook(dispatcher))

    assert bot.session is proxy_session
    assert bot.get_calls == 2
    assert bot.set_calls == [
        {
            "url": "https://bot.example.test/tg/webhook",
            "secret_token": "webhook-secret",
            "drop_pending_updates": True,
            "allowed_updates": ["message"],
        }
    ]


def test_telegram_startup_step_returns_true_on_success():
    calls = []

    async def successful_step():
        calls.append("ok")

    result = asyncio.run(
        _run_telegram_startup_step(
            "setting bot commands",
            successful_step,
            "unexpected",
        )
    )

    assert result is True
    assert calls == ["ok"]


def test_telegram_startup_step_can_be_limited_for_tests(caplog):
    async def failing_step():
        raise TelegramNetworkError(method=object(), message="temporary dns failure")

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(
            _run_telegram_startup_step(
                "setting bot commands",
                failing_step,
                "unexpected",
                attempts=2,
                retry_delay_seconds=0,
            )
        )

    assert result is False
    assert "after 2 attempts" in caplog.text


def test_run_bot_propagates_resolved_bot_username_to_services(monkeypatch):
    allow_get_me = asyncio.Event()
    captured: dict[str, object] = {}

    class FakeBot:
        async def get_me(self):
            await allow_get_me.wait()
            return SimpleNamespace(username="real_shop_bot")

    settings = Settings(
        _env_file=None,
        BOT_TOKEN="123456:test-token",
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        REDIS_URL="",
        SUBSCRIPTION_MINI_APP_URL="",
    )
    runtime = RuntimeBootstrap(
        settings=settings,
        session_factory=MagicMock(),
        bot=FakeBot(),
        i18n=MagicMock(),
    )

    async def fake_build_and_start_web_app(dp, *_args, **_kwargs):
        captured["dp"] = dp
        captured["before_notification"] = dp["notification_service"].bot_username
        captured["before_yookassa"] = dp["yookassa_service"]._bot_username_for_default_return
        allow_get_me.set()

    monkeypatch.setattr("bot.main_bot.build_runtime_bootstrap", AsyncMock(return_value=runtime))
    monkeypatch.setattr("bot.main_bot.configure_message_log_notifier", lambda *_args: None)
    monkeypatch.setattr(
        "bot.main_bot.build_dispatcher",
        lambda *_args, **_kwargs: Dispatcher(storage=MemoryStorage()),
    )
    monkeypatch.setattr("bot.main_bot.run_setup", lambda *_args: None)
    monkeypatch.setattr("bot.main_bot.register_core_reactions", lambda *_args: None)
    monkeypatch.setattr("bot.main_bot.register_all_routers", AsyncMock())
    monkeypatch.setattr("bot.main_bot.build_and_start_web_app", fake_build_and_start_web_app)
    monkeypatch.setattr("bot.main_bot.on_shutdown_configured", AsyncMock())

    asyncio.run(run_bot(settings))

    dp = captured["dp"]
    assert captured["before_notification"] == ""
    assert captured["before_yookassa"] == ""
    assert dp["bot_username"] == "real_shop_bot"
    assert dp["notification_service"].bot_username == "real_shop_bot"
    assert (
        dp["notification_service"]._support_ticket_url(42, admin=False)
        == "https://t.me/real_shop_bot?startapp=ticket_42"
    )
    assert dp["yookassa_service"].return_url == "https://t.me/real_shop_bot"
    assert dp["stripe_service"].return_url == "https://t.me/real_shop_bot"
    assert dp["pally_service"].return_url == "https://t.me/real_shop_bot"
    assert dp["rivarapay_service"]._default_return_url == "https://t.me/real_shop_bot"
    assert dp["rollypay_service"].default_return_url == "https://t.me/real_shop_bot"
