import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.handlers.user import start_callbacks, trial_captcha_handler, trial_handler
from bot.middlewares.update_antiflood import UpdateAntiFloodMiddleware
from bot.services import trial_captcha
from config.settings import Settings
from config.settings_trial import TrialSettings
from tests.support.settings_stub import settings_stub


class TrialCaptchaTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_captcha_does_not_require_redis(self) -> None:
        enabled = TrialSettings(_env_file=None).TRIAL_CAPTCHA_ENABLED
        self.assertFalse(enabled)
        with patch.object(trial_captcha, "get_redis", AsyncMock()) as get_redis:
            await trial_captcha.require_trial_captcha(self.settings(enabled), 42)
        get_redis.assert_not_awaited()

    def settings(self, enabled: bool = True) -> Settings:
        return settings_stub(TRIAL_CAPTCHA_ENABLED=enabled, REDIS_KEY_PREFIX="captcha-test")

    async def test_disabled_captcha_does_not_require_redis(self) -> None:
        with patch.object(trial_captcha, "get_redis", AsyncMock()) as get_redis:
            await trial_captcha.require_trial_captcha(self.settings(False), 42)
        get_redis.assert_not_awaited()

    async def test_missing_proof_blocks_direct_activation(self) -> None:
        client = AsyncMock()
        client.exists.return_value = 0
        with (
            patch.object(trial_captcha, "get_redis", AsyncMock(return_value=client)),
            self.assertRaises(trial_captcha.TrialCaptchaError) as raised,
        ):
            await trial_captcha.require_trial_captcha(self.settings(), 42)
        self.assertEqual(
            (raised.exception.status, raised.exception.code), (403, "trial_captcha_required")
        )

    async def test_redis_outage_fails_closed(self) -> None:
        with (
            patch.object(trial_captcha, "get_redis", AsyncMock(side_effect=ConnectionError)),
            self.assertRaises(trial_captcha.TrialCaptchaError) as raised,
        ):
            await trial_captcha.require_trial_captcha(self.settings(), 42)
        self.assertEqual(raised.exception.status, 503)

    async def test_correct_answer_grants_short_user_bound_proof(self) -> None:
        challenge_id = "a" * 32
        digest = hashlib.sha256(f"{challenge_id}:73146".encode()).hexdigest()
        client = AsyncMock()
        client.eval.side_effect = [1, f"{challenge_id}:{digest}"]
        with patch.object(trial_captcha, "get_redis", AsyncMock(return_value=client)):
            await trial_captcha.verify_trial_challenge(self.settings(), 42, challenge_id, "73146")
        client.set.assert_awaited_once_with("captcha-test:trial-captcha:42:proof", "1", ex=600)

    async def test_incorrect_answer_and_replay_never_grant_proof(self) -> None:
        client = AsyncMock()
        client.eval.side_effect = [1, "a" * 32 + ":incorrect", 2, None]
        with patch.object(trial_captcha, "get_redis", AsyncMock(return_value=client)):
            for code in ("trial_captcha_invalid", "trial_captcha_expired"):
                with self.assertRaises(trial_captcha.TrialCaptchaError) as raised:
                    await trial_captcha.verify_trial_challenge(
                        self.settings(), 42, "a" * 32, "73146"
                    )
                self.assertEqual(raised.exception.code, code)
        client.set.assert_not_awaited()

    async def test_rate_limit_stops_challenge_regeneration(self) -> None:
        client = AsyncMock()
        client.eval.return_value = 21
        with (
            patch.object(trial_captcha, "get_redis", AsyncMock(return_value=client)),
            self.assertRaises(trial_captcha.TrialCaptchaError) as raised,
        ):
            await trial_captcha.create_trial_challenge(self.settings(), 42)
        self.assertEqual(raised.exception.status, 429)
        client.set.assert_not_awaited()

    async def test_bot_continue_bypasses_request_cooldown_and_routes_to_trial(self) -> None:
        cid = "a1b2c3d4e5f607089988776655443322"
        i18n = {"current_language": "en", "i18n_instance": SimpleNamespace(gettext=lambda _, k: k)}
        user = SimpleNamespace(id=1001)
        chat_msg = SimpleNamespace(
            chat=SimpleNamespace(id=1001, type="private"), edit_text=AsyncMock()
        )
        cfg = settings_stub(
            TRIAL_CAPTCHA_ENABLED=True,
            TELEGRAM_ACTION_COOLDOWN_ENABLED=True,
            TELEGRAM_TRIAL_CALLBACK_COOLDOWN_SECONDS=30,
            TELEGRAM_BOT_MENU_DISABLED=False,
        )

        def cb_upd(data: str) -> SimpleNamespace:
            cb = SimpleNamespace(from_user=user, message=chat_msg, data=data, answer=AsyncMock())
            return SimpleNamespace(
                event_type="callback_query", message=None, inline_query=None, callback_query=cb
            )

        for context, suffix in ((None, ""), ("bot", ":bot")):
            msg = SimpleNamespace(from_user=user, text="73146", answer=AsyncMock())
            sdata = {"trial_challenge_id": cid, "trial_user_id": 42, "trial_context": context}
            state = SimpleNamespace(get_data=AsyncMock(return_value=sdata), clear=AsyncMock())
            with (
                patch.object(
                    trial_captcha_handler, "require_telegram_account_id", AsyncMock(return_value=42)
                ),
                patch.object(trial_captcha_handler, "verify_trial_challenge", AsyncMock()),
            ):
                await trial_captcha_handler.answer_trial_captcha(msg, state, cfg, AsyncMock(), i18n)

            btn_data = (
                msg.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
            )
            self.assertEqual(btn_data, f"main_action:continue_trial:{cid[:16]}{suffix}")
            self.assertLessEqual(len(btn_data.encode("utf-8")), 64)

            mw, nxt = UpdateAntiFloodMiddleware(cfg), AsyncMock(return_value="ok")
            with patch("bot.middlewares.update_antiflood.get_redis", AsyncMock(return_value=None)):
                req_upd = cb_upd(f"main_action:request_trial{suffix}")
                self.assertEqual(await mw(nxt, req_upd, {}), "ok")
                self.assertEqual(await mw(nxt, cb_upd(btn_data), {}), "ok")
                self.assertIsNone(await mw(nxt, cb_upd(btn_data), {}))

            req = AsyncMock()
            with (
                patch.object(
                    start_callbacks, "require_telegram_account_id", AsyncMock(return_value=42)
                ),
                patch.object(trial_handler, "request_trial_confirmation_handler", req),
            ):
                cb = cb_upd(btn_data).callback_query
                mocks = [AsyncMock() for _ in range(6)]
                await start_callbacks.main_action_callback_handler(cb, state, cfg, i18n, *mocks)
            req.assert_awaited_once()
