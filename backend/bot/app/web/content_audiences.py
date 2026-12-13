"""Audience service used by cabinet content and marketing routes."""

from aiohttp import web

from bot.app.web.context import get_optional_subscription_service, get_session_factory, get_settings
from bot.services.audience_segmentation import AudienceSegmentationService


def resolve_audience_service(request: web.Request) -> AudienceSegmentationService:
    service = request.app.get("audience_segmentation_service")
    if isinstance(service, AudienceSegmentationService):
        return service
    subscription = get_optional_subscription_service(request)
    return AudienceSegmentationService(
        get_session_factory(request),
        panel_service=getattr(subscription, "panel_service", None),
        settings=get_settings(request),
    )
