from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.services.promo_code_service import (
    PROMO_STATUS_ALREADY_USED,
    PROMO_STATUS_NOT_FOUND,
    PROMO_STATUS_REQUIRES_CHECKOUT,
    PROMO_STATUS_STANDALONE,
    PROMO_STATUS_THROTTLED,
    PromoCheckoutRequired,
    PromoCodeService,
    PromoTariffAssigned,
    PromoTariffPreview,
)
from bot.services.promo_effects import PromoEffects


def _status_settings():
    return SimpleNamespace(
        MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
        BRUTE_FORCE_LOCK_SECONDS=60,
        BRUTE_FORCE_MAX_FAILURES=5,
        BRUTE_FORCE_WINDOW_SECONDS=300,
    )


def _status_gettext(lang, key, **kw):
    suffix = ",".join(f"{k}={v}" for k, v in kw.items())
    return f"{key}|{suffix}" if suffix else key


def _status_service():
    i18n = SimpleNamespace(gettext=_status_gettext)
    subscription_service = SimpleNamespace(extend_active_subscription_days=AsyncMock())
    return PromoCodeService(_status_settings(), subscription_service, AsyncMock(), i18n)


class PromoCodeServiceTests(IsolatedAsyncioTestCase):
    async def test_issue_code_releases_archived_duplicate_name(self):
        session = AsyncMock()
        archived = SimpleNamespace(
            promo_code_id=7,
            code="GIFT",
            archived_code=None,
            archived_at=datetime(2026, 1, 2, tzinfo=UTC),
            is_active=False,
        )
        created = SimpleNamespace(promo_code_id=8, code="GIFT")
        lookup = AsyncMock(side_effect=[archived, None, None])

        with (
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_promo_code_by_code",
                lookup,
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.create_promo_code",
                AsyncMock(return_value=created),
            ) as create_promo,
        ):
            result = await PromoCodeService.issue_code(
                session,
                effects=PromoEffects(bonus_days=7),
                code="gift",
                max_activations=3,
                valid_until=None,
                origin="admin",
                created_by_admin_id=100,
            )

        self.assertIs(result, created)
        self.assertEqual(archived.archived_code, "GIFT")
        self.assertTrue(archived.code.startswith("__ARCHIVED_PROMO__7__GIFT"))
        created_payload = create_promo.await_args.args[1]
        self.assertEqual(created_payload["code"], "GIFT")
        self.assertEqual(created_payload["bonus_days"], 7)

    async def test_issue_code_persists_composite_traffic_grants(self):
        session = AsyncMock()
        created = SimpleNamespace(promo_code_id=8, code="STACKED")
        with (
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_promo_code_by_code",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.create_promo_code",
                AsyncMock(return_value=created),
            ) as create_promo,
        ):
            await PromoCodeService.issue_code(
                session,
                effects=PromoEffects(
                    bonus_days=7,
                    regular_traffic_gb=50,
                    premium_traffic_gb=20,
                    applies_to="subscription",
                ),
                code="stacked",
                max_activations=3,
                valid_until=None,
                origin="admin",
                created_by_admin_id=100,
            )

        payload = create_promo.await_args.args[1]
        self.assertEqual(payload["regular_traffic_gb"], 50)
        self.assertEqual(payload["premium_traffic_gb"], 20)

    async def test_upgrade_code_requires_a_paid_period_before_consuming(self):
        service = PromoCodeService(AsyncMock(), AsyncMock(), AsyncMock(), AsyncMock())
        session = AsyncMock()
        session.scalar.return_value = None
        sub = SimpleNamespace(
            user_id=1,
            tariff_key="standard",
            provider="yookassa",
            suspended_at=None,
            gift_terms_snapshot=None,
            status_from_panel="ACTIVE",
        )
        with (
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(return_value=SimpleNamespace(is_banned=False)),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id_for_update",
                AsyncMock(return_value=sub),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation"
            ) as consume,
        ):
            success, reason = await service._apply_tariff_code(
                session, 1, SimpleNamespace(promo_code_id=1), PromoEffects(), str
            )
        self.assertFalse(success)
        self.assertEqual(reason, "promo_tariff_unavailable")
        consume.assert_not_called()

    async def test_upgrade_preview_is_read_only_and_checks_the_displayed_target(self):
        service = _status_service()
        target = SimpleNamespace(
            key="premium",
            enabled=True,
            billing_model="period",
            name=lambda _lang: "Premium",
            monthly_gb=200,
            hwid_device_limit=5,
        )
        current = SimpleNamespace(
            key="standard", billing_model="period", name=lambda _lang: "Standard"
        )
        service.settings.tariffs_config = {"standard": current, "premium": target}
        service.subscription_service._base_hwid_limit_for_tariff = lambda tariff: (
            tariff.hwid_device_limit
        )
        service.subscription_service._tariff_effective_monthly_price = lambda tariff, _: (
            200 if tariff is target else 100
        )
        sub = SimpleNamespace(
            user_id=1,
            tariff_key="standard",
            end_date=datetime(2026, 12, 30, tzinfo=UTC),
            provider="yookassa",
            suspended_at=None,
            gift_terms_snapshot=None,
            status_from_panel="ACTIVE",
        )
        promo = SimpleNamespace(promo_code_id=1, code="UPGRADE")
        with (
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(return_value=SimpleNamespace(is_banned=False)),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id_for_update",
                AsyncMock(return_value=sub),
            ),
            patch(
                "bot.services.promo_code_service.payment_for_active_period",
                AsyncMock(return_value=True),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(),
            ) as consume,
            patch("config.tariffs_config.default_currency_key_for_settings", return_value="RUB"),
        ):
            for previous_target in (None, "old-key"):
                ok, preview = await service._apply_tariff_code(
                    AsyncMock(),
                    1,
                    promo,
                    PromoEffects(target_tariff_key="premium"),
                    lambda key, **values: f"{key} {values}",
                    "en",
                    previous_target,
                )
                self.assertTrue(ok)
                self.assertEqual(preview.target, "premium")
                self.assertIn("2026-12-30", preview.message)
            consume.assert_not_awaited()

    async def test_upgrade_preview_escapes_only_the_telegram_message(self):
        from bot.app.web.webapp.billing_subscription import _tariff_preview_response
        from bot.middlewares.i18n import JsonI18n

        service = _status_service()
        target = SimpleNamespace(
            key="premium",
            enabled=True,
            billing_model="period",
            name=lambda _lang: "Pro <Max>",
            monthly_gb=200.0,
        )
        current = SimpleNamespace(
            key="standard", billing_model="period", name=lambda _lang: "Basic & Co"
        )
        service.settings.tariffs_config = {"standard": current, "premium": target}
        service.subscription_service._base_hwid_limit_for_tariff = lambda _tariff: 5
        service.subscription_service._tariff_effective_monthly_price = lambda tariff, _: (
            200 if tariff is target else 100
        )
        sub = SimpleNamespace(
            user_id=1,
            tariff_key="standard",
            end_date=datetime(2026, 12, 31, 0, 30, tzinfo=timezone(timedelta(hours=3))),
            provider="yookassa",
            suspended_at=None,
            gift_terms_snapshot=None,
            status_from_panel="ACTIVE",
        )
        i18n = JsonI18n("locales", "en")
        with (
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(return_value=SimpleNamespace(is_banned=False)),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id_for_update",
                AsyncMock(return_value=sub),
            ),
            patch(
                "bot.services.promo_code_service.payment_for_active_period",
                AsyncMock(return_value=True),
            ),
            patch("config.tariffs_config.default_currency_key_for_settings", return_value="RUB"),
        ):
            ok, preview = await service._apply_tariff_code(
                AsyncMock(),
                1,
                SimpleNamespace(promo_code_id=1, code="UPGRADE"),
                PromoEffects(target_tariff_key="premium"),
                lambda key, **values: i18n.gettext("en", key, **values),
                "en",
            )
        self.assertTrue(ok)
        assert isinstance(preview, PromoTariffPreview)
        # Telegram HTML: names escaped, the zone named because the bot cannot localize it.
        self.assertIn("Basic &amp; Co → Pro &lt;Max&gt;.", preview.message)
        self.assertIn("devices — 5, traffic — 200 GB.", preview.message)
        self.assertIn("expires on 2026-12-30 21:30 UTC.", preview.message)
        # Web app: raw names and an ISO instant it formats in the reader's zone.
        response = _tariff_preview_response(preview)
        self.assertEqual(response["source_tariff_name"], "Basic & Co")
        self.assertEqual(response["target_tariff_name"], "Pro <Max>")
        self.assertEqual(response["devices_limit"], 5)
        self.assertEqual(response["traffic_limit_gb"], 200.0)
        self.assertEqual(response["end_date"], "2026-12-30T21:30:00+00:00")
        self.assertNotIn("&amp;", str(response))
        self.assertNotIn("&lt;", str(response))

    async def test_confirmed_upgrade_names_the_plan_and_the_expiry_zone(self):
        from bot.app.web.webapp.billing_subscription import _tariff_assigned_response
        from bot.middlewares.i18n import JsonI18n

        service = _status_service()
        target = SimpleNamespace(
            key="premium",
            enabled=True,
            billing_model="period",
            name=lambda _lang: "Pro <Max>",
            monthly_gb=200.0,
        )
        current = SimpleNamespace(
            key="standard", billing_model="period", name=lambda _lang: "Basic & Co"
        )
        service.settings.tariffs_config = {"standard": current, "premium": target}
        service.subscription_service._tariff_effective_monthly_price = lambda tariff, _: (
            200 if tariff is target else 100
        )
        service.subscription_service.switch_tariff_without_payment = AsyncMock(return_value=True)
        sub = SimpleNamespace(
            user_id=1,
            tariff_key="standard",
            end_date=datetime(2026, 12, 31, 0, 30, tzinfo=timezone(timedelta(hours=3))),
            provider="yookassa",
            suspended_at=None,
            gift_terms_snapshot=None,
            status_from_panel="ACTIVE",
        )
        i18n = JsonI18n("locales", "en")
        translate = lambda key, **values: i18n.gettext("en", key, **values)
        with (
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(return_value=SimpleNamespace(is_banned=False)),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id_for_update",
                AsyncMock(return_value=sub),
            ),
            patch(
                "bot.services.promo_code_service.payment_for_active_period",
                AsyncMock(return_value=True),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(return_value=SimpleNamespace()),
            ),
            patch("config.tariffs_config.default_currency_key_for_settings", return_value="RUB"),
        ):
            ok, assigned = await service._apply_tariff_code(
                AsyncMock(),
                1,
                SimpleNamespace(promo_code_id=1, code="UPGRADE"),
                PromoEffects(target_tariff_key="premium"),
                translate,
                "en",
                "premium",
            )
        self.assertTrue(ok)
        assert isinstance(assigned, PromoTariffAssigned)
        self.assertEqual(assigned.tariff_key, "premium")
        self.assertEqual(assigned.tariff_name, "Pro <Max>")
        # Telegram HTML: the escaped plan name, not its key, and the zone named.
        self.assertEqual(
            assigned.bot_message(translate, lang="en"),
            "Plan changed to Pro &lt;Max&gt;. Your subscription expires on 2026-12-30 21:30 UTC.",
        )
        # Web app: the raw name and an ISO instant it formats in the reader's zone.
        response = _tariff_assigned_response(assigned)
        self.assertEqual(response["target_tariff_key"], "premium")
        self.assertEqual(response["target_tariff_name"], "Pro <Max>")
        self.assertEqual(response["end_date"], "2026-12-30T21:30:00+00:00")

    async def test_apply_promo_passes_default_tariff_for_new_bonus_subscription(self):
        end_date = datetime(2026, 1, 8, tzinfo=UTC)
        settings = SimpleNamespace(
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
            BRUTE_FORCE_LOCK_SECONDS=60,
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=300,
            tariffs_config=SimpleNamespace(default_tariff="standard"),
        )
        subscription_service = SimpleNamespace(
            extend_active_subscription_days=AsyncMock(return_value=end_date)
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        service = PromoCodeService(settings, subscription_service, AsyncMock(), i18n)
        session = AsyncMock()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            applies_to="subscription",
        )
        activation = SimpleNamespace(activation_id=10)

        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(return_value=activation),
            ) as consume_activation,
            patch(
                "bot.services.promo_code_service.security_dal.clear_throttle_state",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.events.emit_model",
                AsyncMock(),
            ) as emit_event,
        ):
            success, result = await service.apply_promo_code(
                session=session,
                user_id=42,
                code_input="hello",
                user_lang="en",
            )

        self.assertTrue(success)
        self.assertEqual(result, end_date)
        subscription_service.extend_active_subscription_days.assert_awaited_once_with(
            session=session,
            user_id=42,
            bonus_days=7,
            reason="promo code HELLO",
            tariff_key="standard",
            promo_code_id=5,
        )
        consume_activation.assert_awaited_once()
        consume_kwargs = consume_activation.await_args.kwargs
        self.assertIsNone(consume_kwargs["payment_id"])
        self.assertTrue(consume_kwargs["enforce_limit"])
        self.assertEqual(consume_kwargs["bonus_days"], 7)
        self.assertEqual(consume_kwargs["granted_days"], 7)
        self.assertEqual(consume_kwargs["applies_to"], "subscription")
        emitted_payload = emit_event.await_args.args[0]
        self.assertEqual(emitted_payload.user_id, 42)
        self.assertEqual(emitted_payload.code, "HELLO")
        self.assertEqual(emitted_payload.bonus_days, 7)
        self.assertEqual(emitted_payload.new_end_date, end_date)

    async def test_apply_promo_releases_activation_when_extension_fails(self):
        settings = SimpleNamespace(
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
            BRUTE_FORCE_LOCK_SECONDS=60,
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=300,
            tariffs_config=SimpleNamespace(default_tariff="standard"),
        )
        subscription_service = SimpleNamespace(
            extend_active_subscription_days=AsyncMock(return_value=None)
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        service = PromoCodeService(settings, subscription_service, AsyncMock(), i18n)
        session = AsyncMock()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            applies_to="subscription",
        )

        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(return_value=SimpleNamespace(activation_id=10)),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.release_promo_activation",
                AsyncMock(return_value=True),
            ) as release_activation,
            patch(
                "bot.services.promo_code_service.security_dal.clear_throttle_state",
                AsyncMock(),
            ) as clear_throttle,
            patch(
                "bot.services.promo_code_service.events.emit_model",
                AsyncMock(),
            ) as emit_event,
        ):
            success, result = await service.apply_promo_code(
                session=session,
                user_id=42,
                code_input="hello",
                user_lang="en",
            )

        self.assertFalse(success)
        self.assertEqual(result, "error_applying_promo_bonus")
        release_activation.assert_awaited_once_with(session, 5, 42, payment_id=None)
        clear_throttle.assert_not_awaited()
        emit_event.assert_not_awaited()

    async def test_apply_composite_traffic_grant_uses_persistent_topup_service(self):
        end_date = datetime(2026, 3, 1, tzinfo=UTC)
        tariff = SimpleNamespace(premium_squad_uuids=["premium"])
        settings = SimpleNamespace(
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
            BRUTE_FORCE_LOCK_SECONDS=60,
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=300,
            tariffs_config=SimpleNamespace(
                default_tariff="standard",
                require=lambda key: tariff,
                require_configured=lambda key: tariff,
            ),
        )
        subscription_service = SimpleNamespace(
            extend_active_subscription_days=AsyncMock(),
            grant_promo_entitlements=AsyncMock(return_value={"end_date": end_date}),
        )
        service = PromoCodeService(
            settings,
            subscription_service,
            AsyncMock(),
            SimpleNamespace(gettext=lambda lang, key, **kw: key),
        )
        promo = SimpleNamespace(
            promo_code_id=5,
            code="STACKED",
            bonus_days=7,
            regular_traffic_gb=50,
            premium_traffic_gb=20,
            applies_to="subscription",
        )
        session = AsyncMock()
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id",
                AsyncMock(return_value=SimpleNamespace(tariff_key="standard")),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(return_value=SimpleNamespace(activation_id=10)),
            ) as consume_activation,
            patch(
                "bot.services.promo_code_service.security_dal.clear_throttle_state",
                AsyncMock(),
            ),
            patch("bot.services.promo_code_service.events.emit_model", AsyncMock()) as emit_event,
        ):
            success, result = await service.apply_promo_code(session, 42, "stacked", "en")

        self.assertTrue(success)
        self.assertEqual(result, end_date)
        subscription_service.grant_promo_entitlements.assert_awaited_once_with(
            session=session,
            user_id=42,
            bonus_days=7,
            regular_traffic_gb=50,
            premium_traffic_gb=20,
        )
        consume_kwargs = consume_activation.await_args.kwargs
        self.assertEqual(consume_kwargs["granted_regular_traffic_gb"], 50)
        self.assertEqual(consume_kwargs["granted_premium_traffic_gb"], 20)
        emitted = emit_event.await_args.args[0]
        self.assertEqual(emitted.regular_traffic_gb, 50)
        self.assertEqual(emitted.premium_traffic_gb, 20)

    async def test_traffic_promo_requires_active_subscription_before_consuming(self):
        settings = SimpleNamespace(
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
            BRUTE_FORCE_LOCK_SECONDS=60,
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=300,
            tariffs_config=None,
        )
        service = PromoCodeService(
            settings,
            SimpleNamespace(grant_promo_entitlements=AsyncMock()),
            AsyncMock(),
            SimpleNamespace(gettext=lambda lang, key, **kw: key),
        )
        promo = SimpleNamespace(
            promo_code_id=5,
            code="TRAFFIC",
            bonus_days=0,
            regular_traffic_gb=10,
            applies_to="subscription",
        )
        consume = AsyncMock()
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                consume,
            ),
        ):
            success, result = await service.apply_promo_code(AsyncMock(), 42, "traffic", "en")

        self.assertFalse(success)
        self.assertEqual(result, "promo_code_active_subscription_required")
        consume.assert_not_awaited()

    async def test_apply_bonus_code_requires_checkout_when_payment_mode_enabled(self):
        settings = SimpleNamespace(
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
            BRUTE_FORCE_LOCK_SECONDS=60,
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=300,
        )
        subscription_service = SimpleNamespace(extend_active_subscription_days=AsyncMock())
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        service = PromoCodeService(settings, subscription_service, AsyncMock(), i18n)
        session = AsyncMock()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            bonus_requires_payment=True,
            applies_to="subscription",
        )

        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.consume_promo_activation",
                AsyncMock(),
            ) as consume_activation,
            patch(
                "bot.services.promo_code_service.security_dal.clear_throttle_state",
                AsyncMock(),
            ) as clear_throttle,
        ):
            success, result = await service.apply_promo_code(
                session=session,
                user_id=42,
                code_input="hello",
                user_lang="en",
            )

        self.assertTrue(success)
        self.assertIsInstance(result, PromoCheckoutRequired)
        assert isinstance(result, PromoCheckoutRequired)
        self.assertEqual(result.code, "HELLO")
        self.assertEqual(result.effect_summary, "+7 days")
        self.assertEqual(result.bonus_days, 7)
        subscription_service.extend_active_subscription_days.assert_not_awaited()
        consume_activation.assert_not_awaited()
        clear_throttle.assert_not_awaited()


class PromoCodeStatusTests(IsolatedAsyncioTestCase):
    async def test_status_standalone_for_unused_bonus_code(self):
        service = _status_service()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            applies_to="subscription",
        )
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
        ):
            status = await service.get_promo_code_status(AsyncMock(), 42, "hello", "en")

        self.assertEqual(status.status, PROMO_STATUS_STANDALONE)
        self.assertEqual(status.code, "HELLO")
        self.assertEqual(status.bonus_days, 7)
        self.assertEqual(status.effect_summary, "+7 days")

    async def test_status_requires_checkout_for_discount_code(self):
        service = _status_service()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="SALE20",
            bonus_days=0,
            discount_percent=20,
            applies_to="subscription",
            min_subscription_days=90,
        )
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=None),
            ),
        ):
            status = await service.get_promo_code_status(AsyncMock(), 42, "sale20", "en")

        self.assertEqual(status.status, PROMO_STATUS_REQUIRES_CHECKOUT)
        self.assertEqual(status.code, "SALE20")
        self.assertEqual(status.discount_percent, 20)
        self.assertEqual(status.min_subscription_days, 90)

    async def test_status_already_used_includes_dates(self):
        service = _status_service()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            applies_to="subscription",
        )
        activation = SimpleNamespace(activated_at=datetime(2026, 6, 1, tzinfo=UTC))
        active_subscription = SimpleNamespace(end_date=datetime(2026, 8, 1, tzinfo=UTC))
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=activation),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id",
                AsyncMock(return_value=active_subscription),
            ),
        ):
            status = await service.get_promo_code_status(AsyncMock(), 42, "hello", "en")

        self.assertEqual(status.status, PROMO_STATUS_ALREADY_USED)
        self.assertIn("promo_code_already_used_details", status.message)
        self.assertIn("date=2026-06-01", status.message)
        self.assertIn("promo_code_already_used_subscription_until", status.message)
        self.assertIn("end_date=2026-08-01", status.message)
        self.assertEqual(status.subscription_end_date, active_subscription.end_date)

    async def test_status_not_found_records_throttle_failure(self):
        service = _status_service()
        record_failure = AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None))
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.promo_code_service.security_dal.record_throttle_failure",
                record_failure,
            ),
        ):
            status = await service.get_promo_code_status(AsyncMock(), 42, "nope", "en")

        self.assertEqual(status.status, PROMO_STATUS_NOT_FOUND)
        self.assertIn("promo_code_not_found", status.message)
        record_failure.assert_awaited_once()

    async def test_status_throttled_when_locked(self):
        service = _status_service()
        with patch(
            "bot.services.promo_code_service.security_dal.check_throttle",
            AsyncMock(return_value=SimpleNamespace(locked=True, retry_after=30)),
        ):
            status = await service.get_promo_code_status(AsyncMock(), 42, "hello", "en")

        self.assertEqual(status.status, PROMO_STATUS_THROTTLED)
        self.assertIn("seconds=30", status.message)

    async def test_apply_already_used_message_includes_activation_date(self):
        service = _status_service()
        promo = SimpleNamespace(
            promo_code_id=5,
            code="HELLO",
            bonus_days=7,
            applies_to="subscription",
        )
        activation = SimpleNamespace(activated_at=datetime(2026, 6, 1, tzinfo=UTC))
        with (
            patch(
                "bot.services.promo_code_service.security_dal.check_throttle",
                AsyncMock(return_value=SimpleNamespace(locked=False, retry_after=None)),
            ),
            patch(
                "bot.services.promo_code_service.user_dal.lock_user_by_id",
                AsyncMock(),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_active_promo_code_by_code_str",
                AsyncMock(return_value=promo),
            ),
            patch(
                "bot.services.promo_code_service.promo_code_dal.get_user_activation_for_promo",
                AsyncMock(return_value=activation),
            ),
            patch(
                "bot.services.promo_code_service.subscription_dal.get_active_subscription_by_user_id",
                AsyncMock(return_value=None),
            ),
        ):
            success, result = await service.apply_promo_code(
                session=AsyncMock(),
                user_id=42,
                code_input="hello",
                user_lang="en",
            )

        self.assertFalse(success)
        self.assertIn("promo_code_already_used_details", str(result))
        self.assertIn("date=2026-06-01", str(result))
