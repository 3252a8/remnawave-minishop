"""Update a user's referral payout preference from their administrator card."""

from aiohttp import web

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.webapp.referral_preference import ReferralPreferenceBody
from bot.services.referral_traffic import user_can_choose_reward
from db.dal import message_log_dal, user_dal

from .auth import _require_admin_user_id
from .common import _error, _ok
from .users_listing import _invalidate_after_admin_user_mutation


async def admin_user_referral_preference_route(request: web.Request) -> web.Response:
    actor_id = _require_admin_user_id(request)
    target_id = int(request.match_info["user_id"])
    body = await parse_body_or_400(request, ReferralPreferenceBody)
    settings = get_settings(request)
    async with get_session_factory(request)() as session, session.begin():
        user = await user_dal.lock_user_by_id(session, target_id)
        if user is None:
            return _error(404, "not_found")
        if not await user_can_choose_reward(session, settings, user):
            return _error(409, "referral_choice_disabled")
        use_balance = body.choice == "balance"
        if user.referral_reward_balance != use_balance:
            user.referral_reward_balance = use_balance
            await message_log_dal.create_message_log_no_commit(
                session,
                {
                    "user_id": actor_id,
                    "target_user_id": target_id,
                    "is_admin_event": True,
                    "event_type": "admin_referral_reward_choice",
                    "content": body.choice,
                },
            )
    await _invalidate_after_admin_user_mutation(settings, target_id, include_devices=False)
    return _ok({"choice": body.choice})
