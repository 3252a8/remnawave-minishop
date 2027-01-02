from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.handlers.admin import user_management_overrides as overrides
from bot.handlers.admin import user_management_state as handlers

LOCALES = Path(__file__).resolve().parents[2] / "locales"


def _i18n(lang: str) -> Any:
    strings = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    # A missing placeholder must fail loudly here, unlike the forgiving production gettext.
    return SimpleNamespace(gettext=lambda _lang, key, **kwargs: strings[key].format(**kwargs))


def test_grant_confirmation_names_the_user_instead_of_raw_placeholders() -> None:
    message = MagicMock()
    message.text = "5"
    message.from_user = None
    message.answer = AsyncMock()
    state = MagicMock()
    state.get_data = AsyncMock(return_value={"target_user_id": 7, "traffic_grant_kind": "regular"})
    state.clear = AsyncMock()
    target = SimpleNamespace(
        user_id=7,
        minishop_id="ms_7",
        first_name="Anna <3",
        last_name=None,
        username=None,
        email=None,
    )
    service = MagicMock()
    service.admin_grant_topup = AsyncMock(return_value={"ok": True})
    with (
        patch.object(handlers.user_dal, "get_user_by_id", AsyncMock(return_value=target)),
        patch.object(
            handlers.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=SimpleNamespace(provider="platega")),
        ),
        patch.object(handlers.message_log_dal, "create_message_log_no_commit", AsyncMock()),
        patch.object(handlers, "ReferralService", side_effect=RuntimeError("stop after reply")),
    ):
        asyncio.run(
            handlers.process_traffic_grant_gb_handler(
                message,
                state,
                cast(Any, SimpleNamespace(DEFAULT_LANGUAGE="en")),
                {"current_language": "en", "i18n_instance": _i18n("en")},
                service,
                AsyncMock(),
            )
        )

    reply = message.answer.await_args_list[0].args[0]
    assert reply == "✅ +5 GB of regular traffic granted to Anna &lt;3 (ID: ms_7)"


@pytest.mark.parametrize("field", ["premium", "devices", "traffic"])
def test_a_typed_limit_does_not_change_shared_access(field: str) -> None:
    message = MagicMock()
    message.text = "5"
    message.answer = AsyncMock()
    state = MagicMock()
    state.get_data = AsyncMock(return_value={"target_user_id": 7, "traffic_grant_kind": "regular"})
    state.clear = AsyncMock()
    shared = SimpleNamespace(provider="family", hwid_device_limit=2, premium_bonus_bytes=0)
    service, session = AsyncMock(), AsyncMock()
    handler = {
        "premium": handlers.process_premium_override_bonus_handler,
        "devices": handlers.process_hwid_device_limit_handler,
        "traffic": handlers.process_traffic_grant_gb_handler,
    }[field]
    with (
        patch.object(handlers.user_dal, "get_user_by_id", AsyncMock()),
        patch.object(
            handlers.subscription_dal,
            "get_active_subscription_by_user_id",
            AsyncMock(return_value=shared),
        ),
    ):
        asyncio.run(
            handler(
                message,
                state,
                cast(Any, SimpleNamespace(DEFAULT_LANGUAGE="en")),
                {"current_language": "en", "i18n_instance": _i18n("en")},
                service,
                session,
            )
        )
    message.answer.assert_awaited_once_with(_i18n("en").gettext("en", "admin_error_shared_access"))
    state.clear.assert_awaited()
    assert service.mock_calls == []
    session.commit.assert_not_awaited()
    assert (shared.hwid_device_limit, shared.premium_bonus_bytes) == (2, 0)


@pytest.mark.parametrize("button", ["premium", "devices"])
def test_a_limit_button_does_not_change_shared_access(button: str) -> None:
    callback = MagicMock()
    callback.answer = AsyncMock()
    shared = SimpleNamespace(provider="family", hwid_device_limit=2, premium_bonus_bytes=0)
    service, session = AsyncMock(), AsyncMock()
    arguments: tuple[Any, ...] = (
        callback,
        SimpleNamespace(user_id=7),
        service,
        session,
        SimpleNamespace(DEFAULT_LANGUAGE="en"),
        _i18n("en"),
        "en",
    )
    with patch.object(
        overrides.subscription_dal,
        "get_active_subscription_by_user_id",
        AsyncMock(return_value=shared),
    ):
        asyncio.run(
            overrides.handle_premium_override_apply(*arguments, unlimited=True, bonus_bytes=5)
            if button == "premium"
            else overrides.handle_hwid_limit_apply(*arguments, hwid_device_limit=0)
        )
    callback.answer.assert_awaited_once_with(
        _i18n("en").gettext("en", "admin_error_shared_access"), show_alert=True
    )
    assert service.mock_calls == []
    session.commit.assert_not_awaited()
    assert (shared.hwid_device_limit, shared.premium_bonus_bytes) == (2, 0)
