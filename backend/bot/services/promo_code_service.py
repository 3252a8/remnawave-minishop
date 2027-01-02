import logging
import re
import secrets
import string
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape as html_escape

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra import events
from bot.infra.event_payloads import PromoCodeAppliedPayload
from bot.infra.promo_policies import PromoRedemptionContext, evaluate_promo_access
from bot.middlewares.i18n import JsonI18n
from bot.services.activation_code_input import validate_code_input, validate_issued_code
from bot.services.partner_common import currency_scale, minor_to_decimal_string
from bot.services.promo_effects import PromoEffects, summarize_effects, validate_effects
from bot.services.reward_service import PROMO_CODE_REWARD_SOURCE, Reward, grant_reward
from bot.services.subscription_days_quotes import payment_for_active_period
from bot.services.subscription_service_impl.entitlement_helpers import subscription_is_shared
from bot.utils.display_datetime import display_expiry
from config.settings import Settings
from db.dal import family_dal, promo_code_dal, security_dal, subscription_dal, user_dal
from db.dal.promo_usage_dal import can_repeat_activation, new_customer_redemption_allowed
from db.models import PromoCode

from .subscription_service import SubscriptionService

logger = logging.getLogger(__name__)

PROMO_STATUS_NOT_FOUND = "not_found"
PROMO_STATUS_ALREADY_USED = "already_used"
PROMO_STATUS_REQUIRES_CHECKOUT = "requires_checkout"
PROMO_STATUS_STANDALONE = "standalone"
PROMO_STATUS_THROTTLED = "throttled"
PROMO_STATUS_UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class PromoBalanceCredited:
    amount_minor: int
    currency: str

    def bot_message(self, translate: Callable[..., str]) -> str:
        amount = minor_to_decimal_string(self.amount_minor, scale=currency_scale(self.currency))
        return translate(
            "promo_balance_credited", amount=amount, currency=html_escape(self.currency)
        )


@dataclass(frozen=True)
class PromoTariffAssigned:
    """A completed upgrade: ``end_date`` is UTC, ``tariff_name`` is in the user's language.

    The web app formats the raw fields itself, so the name stays unescaped and the expiry is
    shown in the viewer's time zone; ``bot_message`` is the Telegram HTML for the bot.
    """

    tariff_key: str
    end_date: datetime
    tariff_name: str = ""

    def bot_message(
        self, translate: Callable[..., str], *, settings: object = None, lang: str = "ru"
    ) -> str:
        return translate(
            "promo_tariff_success",
            tariff=html_escape(self.tariff_name or self.tariff_key),
            date=display_expiry(self.end_date, settings, lang, with_time=True),
        )


@dataclass(frozen=True)
class PromoTariffPreview:
    """Upgrade terms shown before the code is spent.

    ``message`` is Telegram HTML for the bot. The web app formats the raw fields itself,
    so tariff names stay unescaped and the expiry is shown in the viewer's time zone.
    """

    code: str
    target: str
    message: str
    source_name: str = ""
    target_name: str = ""
    devices_limit: int | None = None
    traffic_limit_gb: float | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True)
class PromoCheckoutRequired:
    code: str
    effect_summary: str
    applies_to: str
    bonus_days: int = 0
    regular_traffic_gb: float = 0
    premium_traffic_gb: float = 0
    discount_percent: float | None = None
    duration_multiplier: float | None = None
    traffic_multiplier: float | None = None
    min_subscription_months: int | None = None
    min_subscription_days: int | None = None
    min_traffic_gb: float | None = None


@dataclass(frozen=True)
class PromoCodeStatus:
    """Read-only verdict on how a promo code relates to a specific user.

    ``message`` carries the localized human explanation for terminal states
    (already used / not found / throttled) so both the bot and the web app can
    show it verbatim.
    """

    status: str
    code: str = ""
    message: str = ""
    effect_summary: str = ""
    applies_to: str = "all"
    min_subscription_months: int | None = None
    min_subscription_days: int | None = None
    min_traffic_gb: float | None = None
    bonus_days: int = 0
    regular_traffic_gb: float = 0
    premium_traffic_gb: float = 0
    balance_amount_minor: int = 0
    balance_currency: str | None = None
    discount_percent: float | None = None
    duration_multiplier: float | None = None
    traffic_multiplier: float | None = None
    activated_at: datetime | None = None
    subscription_end_date: datetime | None = None
    retry_after: int | None = None


class PromoCodeService:
    def __init__(
        self,
        settings: Settings,
        subscription_service: SubscriptionService,
        bot: Bot | None,
        i18n: JsonI18n,
    ):
        self.settings = settings
        self.subscription_service = subscription_service
        self.bot = bot
        self.i18n = i18n

    def _throttle_identifier(self, user_id: int) -> str:
        return f"user:{int(user_id)}"

    @staticmethod
    def _normalize_code(value: str) -> str:
        return str(value or "").strip().upper()

    @staticmethod
    def _generate_code() -> str:
        alphabet = string.ascii_uppercase + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(10))

    @staticmethod
    async def issue_code(
        session: AsyncSession,
        *,
        effects: PromoEffects,
        code: str | None,
        max_activations: int,
        max_uses_per_user: int | None = 1,
        valid_until: datetime | None,
        origin: str,
        created_by_admin_id: int | None,
        user_id: int | None = None,
        owner_plugin_id: str | None = None,
        issuer_plugin_id: str | None = None,
        issuance_reason: str | None = None,
        max_duration_multiplier: float = 12.0,
        max_traffic_multiplier: float = 12.0,
    ) -> PromoCode:
        validate_effects(
            effects,
            max_duration_multiplier=max_duration_multiplier,
            max_traffic_multiplier=max_traffic_multiplier,
        )
        effects.validate_user_limit(max_uses_per_user)
        if effects.has_balance_credit and not effects.balance_currency:
            raise ValueError("promo_balance_currency_required")
        normalized_origin = str(origin or "admin").strip()[:32] or "admin"
        if owner_plugin_id is not None and (
            not re.fullmatch(r"[a-z][a-z0-9-]{1,63}", owner_plugin_id) or user_id is None
        ):
            raise ValueError("invalid_plugin_code_owner")
        if issuer_plugin_id is not None and (
            not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", issuer_plugin_id) or user_id is None
        ):
            raise ValueError("invalid_plugin_code_issuer")
        reason = (issuance_reason or "").strip()
        if len(reason) > 128 or (reason and issuer_plugin_id is None and owner_plugin_id is None):
            raise ValueError("invalid_code_issuance_reason")
        normalized_code = validate_issued_code(code) if code is not None else ""
        if normalized_code:
            existing = await promo_code_dal.get_promo_code_by_code(session, normalized_code)
            if existing is not None and getattr(existing, "archived_at", None) is not None:
                await promo_code_dal.release_archived_promo_code(session, existing)
                existing = await promo_code_dal.get_promo_code_by_code(session, normalized_code)
            if existing is not None:
                raise ValueError("duplicate_code")
        else:
            for _ in range(32):
                candidate = PromoCodeService._generate_code()
                existing = await promo_code_dal.get_promo_code_by_code(session, candidate)
                if existing is not None and getattr(existing, "archived_at", None) is not None:
                    await promo_code_dal.release_archived_promo_code(session, existing)
                    existing = await promo_code_dal.get_promo_code_by_code(session, candidate)
                if existing is None:
                    normalized_code = candidate
                    break
            if not normalized_code:
                raise ValueError("code_generation_failed")

        return await promo_code_dal.create_promo_code(
            session,
            {
                "code": normalized_code,
                "bonus_days": effects.bonus_days,
                "regular_traffic_gb": effects.regular_traffic_gb or None,
                "premium_traffic_gb": effects.premium_traffic_gb or None,
                "balance_amount_minor": effects.balance_amount_minor or None,
                "balance_currency": effects.balance_currency
                if effects.has_balance_credit
                else None,
                "discount_percent": effects.discount_percent,
                "duration_multiplier": (
                    effects.duration_multiplier if effects.duration_multiplier != 1.0 else None
                ),
                "traffic_multiplier": (
                    effects.traffic_multiplier if effects.traffic_multiplier != 1.0 else None
                ),
                "bonus_requires_payment": bool(
                    effects.bonus_requires_payment and effects.has_fixed_grant
                ),
                "new_customers_only": bool(effects.new_customers_only),
                "applies_to": effects.applies_to,
                "min_subscription_months": effects.min_subscription_months,
                "min_subscription_days": effects.min_subscription_days,
                "subscription_tariff_key": effects.subscription_tariff_key,
                "target_tariff_key": effects.target_tariff_key,
                "exact_subscription_days": effects.exact_subscription_days,
                "min_traffic_gb": effects.min_traffic_gb,
                "origin": normalized_origin,
                "owner_plugin_id": owner_plugin_id,
                "issuer_plugin_id": issuer_plugin_id,
                "issuance_reason": reason or None,
                "max_activations": int(max_activations),
                "max_uses_per_user": max_uses_per_user,
                "valid_until": valid_until,
                "created_by_admin_id": created_by_admin_id,
                # Naming a customer is what makes the code personal.
                "user_id": int(user_id) if user_id else None,
                "is_active": True,
            },
        )

    async def _already_used_message(
        self,
        session: AsyncSession,
        user_id: int,
        code_display: str,
        activated_at: datetime | None,
        translate: Callable[..., str],
        lang: str = "ru",
    ) -> tuple[str, datetime | None]:
        """Build the localized "you already used this code" explanation.

        Includes the activation date when known and the active subscription end
        date when the user still has one, so the user understands why the code
        no longer applies and what they currently have.
        """
        if activated_at is not None:
            message = translate(
                "promo_code_already_used_details",
                code=code_display,
                date=display_expiry(activated_at, self.settings, lang),
            )
        else:
            message = translate("promo_code_already_used_by_user", code=code_display)

        subscription_end: datetime | None = None
        try:
            active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
            subscription_end = getattr(active, "end_date", None) if active else None
        except Exception:
            logger.debug("Active subscription lookup failed for user %s.", user_id, exc_info=True)
        if subscription_end is not None:
            message = (
                f"{message} "
                + translate(
                    "promo_code_already_used_subscription_until",
                    end_date=display_expiry(subscription_end, self.settings, lang),
                )
            ).strip()
        return message, subscription_end

    async def get_promo_code_status(
        self,
        session: AsyncSession,
        user_id: int,
        code_input: str,
        user_lang: str,
    ) -> PromoCodeStatus:
        """Read-only classification of a code for a user (deeplink pre-check).

        Mirrors ``apply_promo_code`` validation without consuming anything.
        Unknown codes still count towards the apply throttle so this endpoint
        cannot be used to enumerate codes faster than apply itself.
        """
        _ = lambda k, **kw: self.i18n.gettext(user_lang, k, **kw)
        preserve_case = bool(
            getattr(self.settings, "MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED", False)
        )
        try:
            code_input_clean = validate_code_input(code_input)
        except (ValueError, TypeError, AttributeError):
            return PromoCodeStatus(
                status=PROMO_STATUS_NOT_FOUND, message=_("promo_code_not_found", code="")
            )
        lookup_code = code_input_clean if preserve_case else code_input_clean.upper()
        code_display = html_escape(lookup_code[:100], quote=False)
        throttle_identifier = self._throttle_identifier(user_id)

        throttle = await security_dal.check_throttle(
            session,
            scope=security_dal.PROMO_CODE_APPLY_SCOPE,
            identifier=throttle_identifier,
        )
        if throttle.locked:
            return PromoCodeStatus(
                status=PROMO_STATUS_THROTTLED,
                retry_after=throttle.retry_after,
                code=lookup_code,
                message=_(
                    "promo_code_too_many_attempts",
                    seconds=throttle.retry_after
                    or max(1, int(self.settings.BRUTE_FORCE_LOCK_SECONDS)),
                ),
            )

        promo_data = await promo_code_dal.get_active_promo_code_by_code_str(
            session, lookup_code, preserve_case=preserve_case
        )
        if promo_data is not None:
            access = await evaluate_promo_access(
                PromoRedemptionContext(
                    session=session,
                    user_id=user_id,
                    promo_model=promo_data,
                    effects=PromoEffects.from_model(promo_data),
                    sale_mode_base="standalone",
                )
            )
            if not access.allowed:
                promo_data = None
        if not promo_data:
            throttle_result = await security_dal.record_throttle_failure(
                session,
                scope=security_dal.PROMO_CODE_APPLY_SCOPE,
                identifier=throttle_identifier,
                max_failures=self.settings.BRUTE_FORCE_MAX_FAILURES,
                window_seconds=self.settings.BRUTE_FORCE_WINDOW_SECONDS,
                lock_seconds=self.settings.BRUTE_FORCE_LOCK_SECONDS,
            )
            if throttle_result.locked:
                return PromoCodeStatus(
                    status=PROMO_STATUS_THROTTLED,
                    retry_after=throttle_result.retry_after,
                    code=lookup_code,
                    message=_(
                        "promo_code_too_many_attempts",
                        seconds=throttle_result.retry_after
                        or max(1, int(self.settings.BRUTE_FORCE_LOCK_SECONDS)),
                    ),
                )
            return PromoCodeStatus(
                status=PROMO_STATUS_NOT_FOUND,
                code=lookup_code,
                message=_("promo_code_not_found", code=code_display),
            )

        applied_code = str(promo_data.code or lookup_code)
        code_display = html_escape(applied_code[:100], quote=False)
        existing_activation = await promo_code_dal.get_user_activation_for_promo(
            session, promo_data.promo_code_id, user_id
        )
        effects = PromoEffects.from_model(promo_data)
        if existing_activation and (
            not effects.allows_repeat_purchases
            or not await can_repeat_activation(
                session,
                promo_data.promo_code_id,
                user_id,
                getattr(promo_data, "max_uses_per_user", 1),
            )
        ):
            activated_at = getattr(existing_activation, "activated_at", None)
            message, subscription_end = await self._already_used_message(
                session, user_id, code_display, activated_at, _, user_lang
            )
            return PromoCodeStatus(
                status=PROMO_STATUS_ALREADY_USED,
                code=applied_code,
                message=message,
                activated_at=activated_at,
                subscription_end_date=subscription_end,
            )

        if effects.new_customers_only and not await new_customer_redemption_allowed(
            session, user_id, promo_code_id=int(promo_data.promo_code_id)
        ):
            return PromoCodeStatus(
                status=PROMO_STATUS_UNAVAILABLE,
                code=applied_code,
                message=_("promo_code_new_customers_only"),
            )

        if effects.has_balance_credit and (problem := self._balance_problem(effects)):
            return PromoCodeStatus(
                status=PROMO_STATUS_UNAVAILABLE, code=applied_code, message=_(problem)
            )
        summary = summarize_effects(effects)
        if not effects.can_apply_standalone:
            return PromoCodeStatus(
                status=PROMO_STATUS_REQUIRES_CHECKOUT,
                code=applied_code,
                effect_summary=summary,
                applies_to=effects.applies_to,
                bonus_days=effects.bonus_days,
                regular_traffic_gb=effects.regular_traffic_gb,
                premium_traffic_gb=effects.premium_traffic_gb,
                discount_percent=effects.discount_percent,
                duration_multiplier=(
                    effects.duration_multiplier if effects.duration_multiplier != 1.0 else None
                ),
                traffic_multiplier=(
                    effects.traffic_multiplier if effects.traffic_multiplier != 1.0 else None
                ),
                min_subscription_months=effects.min_subscription_months,
                min_subscription_days=effects.min_subscription_days,
                min_traffic_gb=effects.min_traffic_gb,
            )
        return PromoCodeStatus(
            status=PROMO_STATUS_STANDALONE,
            code=applied_code,
            message=_("promo_tariff_details", tariff=html_escape(effects.target_tariff_key))
            if effects.target_tariff_key
            else "",
            effect_summary=summary,
            applies_to=effects.applies_to,
            bonus_days=int(effects.bonus_days or 0),
            regular_traffic_gb=effects.regular_traffic_gb,
            premium_traffic_gb=effects.premium_traffic_gb,
            balance_amount_minor=effects.balance_amount_minor,
            balance_currency=effects.balance_currency,
        )

    async def apply_promo_code(
        self,
        session: AsyncSession,
        user_id: int,
        code_input: str,
        user_lang: str,
        *,
        confirmed_target: str | None = None,
    ) -> tuple[
        bool,
        datetime
        | str
        | PromoBalanceCredited
        | PromoCheckoutRequired
        | PromoTariffAssigned
        | PromoTariffPreview,
    ]:
        _ = lambda k, **kw: self.i18n.gettext(user_lang, k, **kw)
        preserve_case = bool(
            getattr(self.settings, "MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED", False)
        )
        try:
            code_input_clean = validate_code_input(code_input)
        except (ValueError, TypeError, AttributeError):
            return False, _("promo_code_not_found", code="")
        lookup_code = code_input_clean if preserve_case else code_input_clean.upper()
        code_display = html_escape(lookup_code[:100], quote=False)
        throttle_identifier = self._throttle_identifier(user_id)

        throttle = await security_dal.check_throttle(
            session,
            scope=security_dal.PROMO_CODE_APPLY_SCOPE,
            identifier=throttle_identifier,
        )
        if throttle.locked:
            return False, _(
                "promo_code_too_many_attempts",
                seconds=throttle.retry_after or max(1, int(self.settings.BRUTE_FORCE_LOCK_SECONDS)),
            )

        # Acquire the user lock before promo_codes FOR UPDATE so standalone
        # activation follows the same users -> promo_codes lock order as payments.
        await user_dal.lock_user_by_id(session, user_id)
        promo_data = await promo_code_dal.get_active_promo_code_by_code_str(
            session, lookup_code, preserve_case=preserve_case, for_update=True
        )
        if promo_data is not None:
            access = await evaluate_promo_access(
                PromoRedemptionContext(
                    session=session,
                    user_id=user_id,
                    promo_model=promo_data,
                    effects=PromoEffects.from_model(promo_data),
                    sale_mode_base="standalone",
                )
            )
            if not access.allowed:
                promo_data = None

        if not promo_data:
            throttle_result = await security_dal.record_throttle_failure(
                session,
                scope=security_dal.PROMO_CODE_APPLY_SCOPE,
                identifier=throttle_identifier,
                max_failures=self.settings.BRUTE_FORCE_MAX_FAILURES,
                window_seconds=self.settings.BRUTE_FORCE_WINDOW_SECONDS,
                lock_seconds=self.settings.BRUTE_FORCE_LOCK_SECONDS,
            )
            if throttle_result.locked:
                return False, _(
                    "promo_code_too_many_attempts",
                    seconds=throttle_result.retry_after
                    or max(1, int(self.settings.BRUTE_FORCE_LOCK_SECONDS)),
                )
            return False, _("promo_code_not_found", code=code_display)

        applied_code = str(promo_data.code or lookup_code)
        code_display = html_escape(applied_code[:100], quote=False)
        existing_activation = await promo_code_dal.get_user_activation_for_promo(
            session, promo_data.promo_code_id, user_id
        )
        effects = PromoEffects.from_model(promo_data)
        if existing_activation and (
            not effects.allows_repeat_purchases
            or not await can_repeat_activation(
                session,
                promo_data.promo_code_id,
                user_id,
                getattr(promo_data, "max_uses_per_user", 1),
            )
        ):
            message, _end = await self._already_used_message(
                session,
                user_id,
                code_display,
                getattr(existing_activation, "activated_at", None),
                _,
                user_lang,
            )
            return False, message

        if effects.new_customers_only and not await new_customer_redemption_allowed(
            session, user_id, promo_code_id=int(promo_data.promo_code_id)
        ):
            return False, _("promo_code_new_customers_only")

        if confirmed_target and not effects.target_tariff_key:
            return False, _("promo_tariff_unavailable")
        if effects.target_tariff_key:
            return await self._apply_tariff_code(
                session, user_id, promo_data, effects, _, user_lang, confirmed_target
            )
        if effects.has_balance_credit:
            return await self._apply_balance_code(session, user_id, promo_data, effects, _)
        if not effects.can_apply_standalone:
            return True, PromoCheckoutRequired(
                code=applied_code,
                effect_summary=summarize_effects(effects),
                applies_to=effects.applies_to,
                bonus_days=effects.bonus_days,
                regular_traffic_gb=effects.regular_traffic_gb,
                premium_traffic_gb=effects.premium_traffic_gb,
                discount_percent=effects.discount_percent,
                duration_multiplier=(
                    effects.duration_multiplier if effects.duration_multiplier != 1.0 else None
                ),
                traffic_multiplier=(
                    effects.traffic_multiplier if effects.traffic_multiplier != 1.0 else None
                ),
                min_subscription_months=effects.min_subscription_months,
                min_subscription_days=effects.min_subscription_days,
                min_traffic_gb=effects.min_traffic_gb,
            )

        bonus_days = effects.bonus_days
        default_tariff_key = None
        tariffs_config = getattr(self.settings, "tariffs_config", None)
        if tariffs_config:
            default_tariff_key = getattr(tariffs_config, "default_tariff", None)

        if await family_dal.holds_access(session, user_id):
            active_sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
            if active_sub is None or subscription_is_shared(active_sub):
                return False, _("promo_code_shared_access")
        if effects.has_traffic_grant:
            active_sub = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
            if not active_sub:
                return False, _("promo_code_active_subscription_required")
            if effects.premium_traffic_gb > 0:
                try:
                    active_tariff = (
                        tariffs_config.require_configured(active_sub.tariff_key)
                        if tariffs_config and active_sub.tariff_key
                        else None
                    )
                except (KeyError, ValueError):
                    active_tariff = None
                if active_tariff is None or not active_tariff.premium_squad_uuids:
                    return False, _("promo_code_premium_traffic_unavailable")

        activation = await promo_code_dal.consume_promo_activation(
            session,
            promo_data.promo_code_id,
            user_id,
            payment_id=None,
            enforce_limit=True,
            effect_summary=summarize_effects(effects),
            bonus_days=effects.bonus_days,
            regular_traffic_gb=effects.regular_traffic_gb or None,
            premium_traffic_gb=effects.premium_traffic_gb or None,
            discount_percent=effects.discount_percent,
            duration_multiplier=(
                effects.duration_multiplier if effects.duration_multiplier != 1.0 else None
            ),
            traffic_multiplier=(
                effects.traffic_multiplier if effects.traffic_multiplier != 1.0 else None
            ),
            applies_to=effects.applies_to,
            granted_days=bonus_days,
            granted_regular_traffic_gb=effects.regular_traffic_gb or None,
            granted_premium_traffic_gb=effects.premium_traffic_gb or None,
        )
        if activation is None:
            logger.warning(
                "Failed to consume code %s for standalone activation by user %s",
                promo_data.code,
                user_id,
            )
            return False, _("error_applying_promo_bonus")

        if effects.has_traffic_grant:
            grant_result = await self.subscription_service.grant_promo_entitlements(
                session=session,
                user_id=user_id,
                bonus_days=bonus_days,
                regular_traffic_gb=effects.regular_traffic_gb,
                premium_traffic_gb=effects.premium_traffic_gb,
            )
            new_end_date = grant_result.get("end_date") if grant_result else None
        else:
            new_end_date = await self.subscription_service.extend_active_subscription_days(
                session=session,
                user_id=user_id,
                bonus_days=bonus_days,
                reason=f"promo code {applied_code}",
                tariff_key=default_tariff_key,
                promo_code_id=int(promo_data.promo_code_id),
            )

        if not new_end_date:
            await promo_code_dal.release_promo_activation(
                session,
                promo_data.promo_code_id,
                user_id,
                payment_id=None,
            )
            return False, _("error_applying_promo_bonus")

        await events.emit_model(
            PromoCodeAppliedPayload(
                user_id=user_id,
                code=applied_code,
                bonus_days=bonus_days,
                regular_traffic_gb=effects.regular_traffic_gb,
                premium_traffic_gb=effects.premium_traffic_gb,
                new_end_date=new_end_date,
            )
        )

        return True, new_end_date

    def _balance_problem(self, effects: PromoEffects) -> str | None:
        balance = self.settings.balance_settings
        if not balance.enabled:
            return "promo_balance_disabled"
        if effects.balance_currency != balance.currency:
            return "promo_balance_currency_changed"
        return None

    async def _apply_balance_code(
        self,
        session: AsyncSession,
        user_id: int,
        promo: PromoCode,
        effects: PromoEffects,
        translate: Callable[..., str],
    ) -> tuple[bool, str | PromoBalanceCredited]:
        if problem := self._balance_problem(effects):
            return False, translate(problem)
        currency = self.settings.balance_settings.currency
        # Some bot callers commit a failed request to keep throttle updates. Roll back
        # the activation and reward together if posting the balance raises.
        async with session.begin_nested():
            activation = await promo_code_dal.consume_promo_activation(
                session,
                promo.promo_code_id,
                user_id,
                effect_summary=summarize_effects(effects),
                applies_to=effects.applies_to,
                balance_amount_minor=effects.balance_amount_minor,
                balance_currency=currency,
            )
            if activation is None:
                return False, translate("error_applying_promo_bonus")
            await grant_reward(
                session,
                self.settings,
                user_id=user_id,
                source=PROMO_CODE_REWARD_SOURCE,
                event_key=str(activation.activation_id),
                reward=Reward(amount_minor=effects.balance_amount_minor),
                expected_currency=currency,
            )
        return True, PromoBalanceCredited(effects.balance_amount_minor, currency)

    async def _apply_tariff_code(
        self,
        session: AsyncSession,
        user_id: int,
        promo: PromoCode,
        effects: PromoEffects,
        translate: Callable[..., str],
        user_lang: str = "en",
        confirmed_target: str | None = None,
    ) -> tuple[bool, str | PromoTariffAssigned | PromoTariffPreview]:
        user = await user_dal.lock_user_by_id(session, user_id)
        if not user or user.is_banned:
            return False, translate("promo_tariff_unavailable")
        sub = await subscription_dal.get_active_subscription_by_user_id_for_update(session, user_id)
        if (
            not sub
            or sub.suspended_at
            or sub.gift_terms_snapshot
            or str(sub.status_from_panel or "").upper() == "TRIAL"
            or sub.provider
            in {"admin", "trial", "gift", "manual", "registration", "referral", "bonus"}
            or not await payment_for_active_period(session, sub, datetime.now(UTC))
        ):
            return False, translate("promo_tariff_unavailable")
        source, end_date = sub.tariff_key, sub.end_date
        config = self.settings.tariffs_config
        target = config.get(effects.target_tariff_key) if config else None
        current = config.get(source) if config and source else None
        if (
            not current
            or not target
            or not target.enabled
            or current.billing_model != "period"
            or target.billing_model != "period"
        ):
            return False, translate("promo_tariff_unavailable")
        from config.tariffs_config import default_currency_key_for_settings

        currency = default_currency_key_for_settings(self.settings)
        catalog_price = self.subscription_service._tariff_effective_monthly_price
        current_price = catalog_price(current, currency) or 0
        if current_price <= 0 or (catalog_price(target, currency) or 0) <= current_price:
            return False, translate("promo_tariff_unavailable")
        expires_at = end_date if end_date.tzinfo else end_date.replace(tzinfo=UTC)
        expires_at = expires_at.astimezone(UTC)
        target_name = target.name(user_lang)
        if confirmed_target != target.key:
            unlimited = translate("promo_tariff_unlimited")
            source_name = current.name(user_lang)
            devices = self.subscription_service._base_hwid_limit_for_tariff(target) or None
            traffic_gb = target.monthly_gb or None
            return True, PromoTariffPreview(
                code=promo.code,
                target=target.key,
                message=translate(
                    "promo_tariff_confirm_details",
                    source=html_escape(source_name),
                    target=html_escape(target_name),
                    expiry=display_expiry(expires_at, self.settings, user_lang, with_time=True),
                    devices=devices or unlimited,
                    traffic=(
                        translate("promo_tariff_traffic_gb", gb=f"{traffic_gb:g}")
                        if traffic_gb
                        else unlimited
                    ),
                ),
                source_name=source_name,
                target_name=target_name,
                devices_limit=devices,
                traffic_limit_gb=float(traffic_gb) if traffic_gb else None,
                expires_at=expires_at,
            )
        activation = await promo_code_dal.consume_promo_activation(
            session,
            promo.promo_code_id,
            user_id,
            payment_id=None,
            enforce_limit=True,
            effect_summary=summarize_effects(effects),
        )
        if not activation:
            return False, translate("promo_tariff_unavailable")
        change = await self.subscription_service.switch_tariff_without_payment(
            session,
            user_id,
            target.key,
            "promo_assign",
            apply_tariff_hwid_limit=True,
            promo_code_id=promo.promo_code_id,
        )
        if not change:
            await session.rollback()
            return False, translate("promo_tariff_unavailable")
        activation.from_tariff_key = source
        activation.to_tariff_key = target.key
        return True, PromoTariffAssigned(target.key, expires_at, target_name)
