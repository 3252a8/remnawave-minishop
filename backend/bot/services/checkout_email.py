"""Eligibility for customer-initiated charges across the cabinet and Telegram."""

from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import Settings
from db.dal import user_email_dal
from db.models import User


def checkout_email_enabled(settings: Settings | None) -> bool:
    if settings is None:
        return False
    return settings.CHECKOUT_VERIFIED_EMAIL_REQUIRED is True and settings.smtp_delivery_configured


async def checkout_email_missing(
    session: AsyncSession, settings: Settings | None, user: User
) -> bool:
    if not checkout_email_enabled(settings) or (user.email and user.email_verified_at):
        return False
    addresses = await user_email_dal.list_user_email_addresses(session, int(user.user_id))
    return not any(address.verified_at for address in addresses)
