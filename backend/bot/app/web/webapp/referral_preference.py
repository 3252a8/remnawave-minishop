from typing import Literal

from aiohttp import web

from bot.app.web.context import get_session_factory, get_settings
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.services.referral_traffic import user_can_choose_reward
from db.dal import user_dal

from .common import _invalidate_webapp_user_caches, _json_error, _require_user_id
from .response_helpers import json_response


class ReferralPreferenceBody(HttpBodyModel):
    choice: Literal["days", "balance"]


async def referral_preference_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    payload = await parse_body_or_400(request, ReferralPreferenceBody)
    settings = get_settings(request)
    async with get_session_factory(request)() as session:
        user = await user_dal.lock_user_by_id(session, user_id)
        if user is None or user.is_banned:
            return _json_error(403, "access_denied", "Access denied")
        if not await user_can_choose_reward(session, settings, user):
            return _json_error(
                409, "referral_choice_disabled", "Referral reward choice is unavailable"
            )
        user.referral_reward_balance = payload.choice == "balance"
        await session.commit()
    await _invalidate_webapp_user_caches(settings, user_id)
    return json_response({"ok": True, "choice": payload.choice})
