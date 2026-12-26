import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.infra import events
from bot.infra.event_payloads import ReferralBonusGrantedPayload, TrialActivatedPayload
from bot.services.trial_terms import account_trial_terms
from db.dal import reward_dal, subscription_dal, user_dal

from ._typing import SubscriptionServiceMixinContract
from .panel_identity import PanelUserCreateOptions

logger = logging.getLogger(__name__)


class TrialSubscriptionMixin(SubscriptionServiceMixinContract):
    async def activate_trial_subscription(
        self,
        session: AsyncSession,
        user_id: int,
        *,
        commit: bool = True,
        emit_event: bool = True,
        captcha_verified_payment: bool = False,
    ) -> dict[str, Any] | None:
        if not captcha_verified_payment:
            from bot.services.trial_captcha import TrialCaptchaError, require_trial_captcha

            try:
                await require_trial_captcha(self.settings, user_id)
            except TrialCaptchaError as exc:
                return {"eligible": True, "activated": False, "message_key": exc.code}
        if not self.settings.TRIAL_ENABLED or self.settings.TRIAL_DURATION_DAYS <= 0:
            return {
                "eligible": False,
                "activated": False,
                "message_key": "trial_feature_disabled",
            }

        # Trial, referral-welcome, account-merge, and paid grants all mutate
        # the same entitlement.  Serialize them before checking history so two
        # simultaneous free-grant requests cannot both pass eligibility.
        db_user = await user_dal.lock_user_by_id(session, user_id, with_suspension=True)
        if not db_user:
            logger.error("User %s not found in DB, cannot activate trial.", user_id)
            return {
                "eligible": False,
                "activated": False,
                "message_key": "user_not_found_for_trial",
            }

        if getattr(
            db_user, "suspended_subscription_id", None
        ) or await self.has_trial_blocking_subscription(session, user_id):
            return {
                "eligible": False,
                "activated": False,
                "message_key": "trial_already_had_subscription_or_trial",
            }

        from bot.services.referral_welcome_trial import referral_welcome_trial_bonus_days

        welcome_bonus_days = await referral_welcome_trial_bonus_days(
            session, self.settings, db_user
        )
        terms = await account_trial_terms(session, self.settings, db_user)
        trial_days = terms.days + welcome_bonus_days
        start_date = datetime.now(UTC)
        end_date = start_date + timedelta(days=trial_days)
        carried_regular, carried_premium = await reward_dal.permanent_traffic(session, user_id)
        baseline = max(0, int(terms.traffic_gb * 1024**3))
        trial_limit = baseline
        if trial_limit:
            trial_limit += carried_regular
        previous_panel_user_uuid = db_user.panel_user_uuid
        trial_squads = self._trial_all_panel_squad_uuids()
        create_options = PanelUserCreateOptions(
            default_expire_days=trial_days,
            default_traffic_limit_bytes=trial_limit,
            default_traffic_limit_strategy=self.settings.TRIAL_TRAFFIC_STRATEGY,
            hwid_device_limit=terms.devices,
            specific_squad_uuids=tuple(trial_squads),
            external_squad_uuid=self.settings.parsed_user_external_squad_uuid,
            is_trial=True,
        )
        panel_link = await self._get_or_create_panel_user_link(
            session,
            user_id,
            db_user,
            create_options=create_options,
        )
        panel_user_uuid = panel_link.panel_user_uuid
        panel_sub_link_id = panel_link.panel_subscription_uuid
        panel_short_uuid = panel_link.panel_short_uuid
        tariff_tag_plan = self._plan_panel_tariff_tag(
            db_user,
            panel_link.panel_user,
            None,
            source="trial_activation",
            is_trial=True,
        )

        if not panel_user_uuid or not panel_sub_link_id:
            logger.error("Failed to get panel link details for trial user %s.", user_id)
            return {
                "eligible": True,
                "activated": False,
                "message_key": "trial_activation_failed_panel_link",
            }

        await subscription_dal.deactivate_other_active_subscriptions(
            session, panel_user_uuid, panel_sub_link_id
        )

        trial_premium_baseline_bytes = (
            max(0, int(terms.premium_gb * 1024**3)) if self._trial_premium_squad_uuids() else 0
        )
        trial_sub_data = {
            "user_id": user_id,
            "panel_user_uuid": panel_user_uuid,
            "panel_subscription_uuid": panel_sub_link_id,
            "start_date": start_date,
            "end_date": end_date,
            "duration_months": 0,
            "duration_days": None,
            "period_semantics": None,
            "is_active": True,
            "status_from_panel": "TRIAL",
            "traffic_limit_bytes": trial_limit,
            "tier_baseline_bytes": baseline,
            "regular_bonus_bytes": carried_regular,
            "premium_bonus_bytes": carried_premium,
            "hwid_device_limit": terms.devices,
            "hwid_device_limit_is_override": False,
            "premium_baseline_bytes": trial_premium_baseline_bytes,
            "premium_topup_balance_bytes": 0,
            "premium_topup_used_bytes": 0,
            "premium_used_bytes": 0,
            "premium_is_limited": False,
            "auto_renew_enabled": False,
            "balance_renewal_provider": None,
            "balance_renewal_tariff_key": None,
            "balance_renewal_duration_days": None,
            "provider": "trial",
            "promo_code_id": None,
            # Short trial: only warn a few hours before it ends, not days ahead.
            "suppress_early_expiry_notifications": True,
        }
        try:
            await subscription_dal.upsert_subscription(session, trial_sub_data)
        except Exception as e_upsert:
            logger.exception(
                "Failed to upsert trial subscription for user %s: %s", user_id, e_upsert
            )
            await session.rollback()
            return {
                "eligible": True,
                "activated": False,
                "message_key": "trial_activation_failed_db",
            }

        created_with_trial_access = bool(
            panel_link.panel_user_created_now
            and not previous_panel_user_uuid
            and panel_link.panel_user
        )
        if created_with_trial_access:
            updated_panel_user = panel_link.panel_user
        else:
            panel_update_payload = self._build_panel_update_payload(
                panel_user_uuid=panel_user_uuid,
                expire_at=end_date,
                status="ACTIVE",
                traffic_limit_bytes=trial_limit,
                traffic_limit_strategy=self.settings.TRIAL_TRAFFIC_STRATEGY,
                hwid_device_limit=terms.devices,
                include_default_squads=False,
            )
            panel_update_payload.update(
                await self.build_effective_panel_squad_fields(
                    session,
                    user_id=user_id,
                    panel_user_uuid=panel_user_uuid,
                    managed_internal_squads=trial_squads,
                    trigger="activation",
                    created_squads=create_options.squad_resolution,
                    include_internal_squads=bool(trial_squads),
                    source="trial_activation",
                )
            )
            panel_update_payload.update(self._panel_identity_payload_for_user(db_user))
            panel_update_payload.update(tariff_tag_plan.verification_payload)

            try:
                updated_panel_user = await self.panel_service.update_user_details_on_panel(
                    panel_user_uuid, panel_update_payload
                )
            except Exception as exc:
                logger.exception(
                    "Panel user details update raised for trial user %s: %s",
                    panel_user_uuid,
                    exc,
                )
                await session.rollback()
                return {
                    "eligible": True,
                    "activated": False,
                    "message_key": "trial_activation_failed_panel_update",
                }
        if not updated_panel_user or updated_panel_user.get("error"):
            logger.warning(
                "Panel user details update FAILED for trial user %s. Response: %s",
                panel_user_uuid,
                updated_panel_user,
            )
            await session.rollback()
            return {
                "eligible": True,
                "activated": False,
                "message_key": "trial_activation_failed_panel_update",
            }
        if tariff_tag_plan.verification_payload:
            confirmed_panel_user = await self._confirmed_panel_entitlement(
                panel_user_uuid,
                updated_panel_user,
                tariff_tag_plan.verification_payload,
                source="trial_activation",
            )
            if confirmed_panel_user is None:
                await session.rollback()
                return {
                    "eligible": True,
                    "activated": False,
                    "message_key": "trial_activation_failed_panel_update",
                }
        else:
            confirmed_panel_user = updated_panel_user
        self._remember_confirmed_panel_tariff_tag(
            db_user,
            tariff_tag_plan,
            confirmed_panel_user,
        )

        from bot.services.referral_traffic import grant_welcome_traffic, welcome_premium_gb
        from bot.services.referral_welcome_trial import eligible_trial_welcome

        if welcome_premium_gb(self.settings) and await eligible_trial_welcome(
            session, self.settings, db_user
        ):
            await grant_welcome_traffic(session, self.settings, db_user)
        elif welcome_bonus_days:
            db_user.referral_welcome_bonus_claimed_at = start_date

        from db.dal.ad_dal import mark_trial_activated

        await mark_trial_activated(session, user_id)
        if commit:
            await session.commit()

        if emit_event:
            await events.emit_model(
                TrialActivatedPayload(
                    user_id=user_id,
                    end_date=end_date,
                    days=trial_days,
                    traffic_gb=terms.traffic_gb,
                )
            )

        if emit_event and welcome_bonus_days:
            await events.emit_model(
                ReferralBonusGrantedPayload(
                    referee_user_id=user_id,
                    referee_bonus_days=welcome_bonus_days,
                    referee_new_end_date=end_date,
                    inviter_bonus_applied=False,
                    payment_db_id=None,
                    reason="welcome",
                ),
                exclude_unset=True,
            )

        final_subscription_url = updated_panel_user.get("subscriptionUrl")
        final_panel_short_uuid = updated_panel_user.get("shortUuid", panel_short_uuid)

        return {
            "eligible": True,
            "activated": True,
            "end_date": end_date,
            "days": trial_days,
            "traffic_gb": terms.traffic_gb,
            "panel_user_uuid": panel_user_uuid,
            "panel_short_uuid": final_panel_short_uuid,
            "subscription_url": final_subscription_url,
        }
