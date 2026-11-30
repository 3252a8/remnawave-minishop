from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web import home_banners as banners
from db.home_banner_model import HomeBanner


class HomeBannerRouteTests(IsolatedAsyncioTestCase):
    async def test_public_banners_use_server_time_and_hide_disabled_or_future_text(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        factory = async_sessionmaker(engine)
        now = datetime.now(UTC)
        future = now + timedelta(hours=2)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(HomeBanner.__table__.create)
            async with factory.begin() as session:
                for title, enabled, start, end in (
                    ("today", True, now - timedelta(hours=1), future),
                    ("later", True, future + timedelta(days=1), None),
                    ("past", True, None, now - timedelta(seconds=1)),
                    ("draft", False, None, None),
                ):
                    session.add(
                        HomeBanner(
                            tone="info",
                            enabled=enabled,
                            texts={"en": {"title": title}},
                            starts_at=start,
                            ends_at=end,
                        )
                    )
            with (
                patch.object(banners, "get_session_factory", return_value=factory),
                patch.object(banners, "_require_user_id", return_value=1),
            ):
                response = await banners.home_banners_route(MagicMock())
            import json

            payload = json.loads(response.body)
            assert [row["texts"]["en"]["title"] for row in payload["banners"]] == ["today"]
            assert datetime.fromisoformat(payload["next_change_at"]) == future
        finally:
            await engine.dispose()


def test_banner_appearance_validation_and_upgrade_defaults():
    base = {"enabled": True, "tone": "info", "texts": {"en": {"title": "News"}}}
    assert banners.BannerWrite.model_validate(base).color is None
    icon = {"color": "#116677", "icon": "🛠️", "icon_custom_emoji_id": "5368651601797984900"}
    assert (
        banners.BannerWrite.model_validate({**base, **icon}).model_dump(include=set(icon)) == icon
    )
    for invalid in ({"color": "url(value)"}, {"icon": "text"}, {"icon_custom_emoji_id": "foo"}):
        with pytest.raises(ValidationError):
            banners.BannerWrite.model_validate({**base, **invalid})


def test_schedule_rejects_reversed_and_timezone_less_boundaries():
    form = {"enabled": True, "tone": "warning", "texts": {"ru": {"title": "Test"}}}
    for start, end in (
        ("2026-06-01T12:00:00Z", "2026-06-01T10:00:00Z"),
        ("2026-06-01T12:00:00", None),
    ):
        with pytest.raises(ValidationError):
            banners.BannerWrite.model_validate({**form, "starts_at": start, "ends_at": end})
