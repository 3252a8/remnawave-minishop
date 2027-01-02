from aiogram import Router

from . import advertiser, family, gifts, promo_user, referral, start, surveys, trial_handler
from .subscription import router as subscription_router

user_router_aggregate = Router(name="user_router_aggregate")

user_router_aggregate.include_router(advertiser.router)
user_router_aggregate.include_router(promo_user.router)
user_router_aggregate.include_router(trial_handler.router)
user_router_aggregate.include_router(gifts.router)
user_router_aggregate.include_router(family.router)
user_router_aggregate.include_router(surveys.router)
user_router_aggregate.include_router(start.router)
user_router_aggregate.include_router(subscription_router)
user_router_aggregate.include_router(referral.router)
