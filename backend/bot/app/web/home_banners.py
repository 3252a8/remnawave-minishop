"""Manage announcements and resolve their visibility against the server clock."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from aiohttp import web
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select, update

from bot.app.web.admin_api_impl.auth import _require_admin_user_id
from bot.app.web.admin_api_impl.common import _error, _ok
from bot.app.web.banner_appearance import banner_emoji_route
from bot.app.web.content_audiences import resolve_audience_service
from bot.app.web.context import get_i18n, get_session_factory
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.request_parsing import parse_body_or_400
from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    USER_SECURITY,
    RouteContract,
    ok_envelope_for,
    register_contract,
)
from bot.app.web.webapp.common import _require_user_id
from bot.services.audience_segmentation import (
    AudienceNotFoundError,
    AudienceUnavailableError,
    ContentAudienceTargets,
)
from bot.services.banner_appearance import BannerAppearance, Tone
from db.dal import home_banner_dal
from db.home_banner_model import HomeBanner


class BannerText(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1200)] = ""


class BannerContent(BannerAppearance):
    enabled: bool
    tone: Tone
    texts: dict[Literal["ru", "en"], BannerText] = Field(min_length=1)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("End must follow start")
        return self


class BannerWrite(BannerContent, HttpBodyModel):
    id: int | None = Field(default=None, gt=0)
    revision: int = Field(default=0, ge=0)
    audience_targets: ContentAudienceTargets | None = None


class BannerAdminItem(BannerContent):
    id: int
    revision: int
    audience_targets: list[str]


class BannerAdminList(BaseModel):
    banners: list[BannerAdminItem]
    templates: dict[str, dict[str, BannerText]]


class BannerVisibleItem(BannerAppearance):
    id: int
    tone: Tone
    texts: dict[str, BannerText]


class BannerVisibleList(BaseModel):
    banners: list[BannerVisibleItem]
    next_change_at: datetime | None


class BannerDismissalBody(HttpBodyModel):
    banner_key: str = Field(
        max_length=120,
        pattern=r"^(?:survey|announcement|maintenance|reward|notice):[A-Za-z0-9._%:-]+$",
    )


class BannerDismissalList(BaseModel):
    dismissed: list[str]


def utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def _admin_item(row: HomeBanner) -> BannerAdminItem:
    return BannerAdminItem.model_validate(
        {
            "id": row.id,
            "revision": row.revision,
            "enabled": row.enabled,
            "tone": row.tone,
            "color": row.color,
            "icon": row.icon,
            "icon_custom_emoji_id": row.icon_custom_emoji_id,
            "texts": row.texts,
            "audience_targets": row.audience_targets,
            "starts_at": utc(row.starts_at),
            "ends_at": utc(row.ends_at),
        }
    )


async def home_banners_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    now = datetime.now(UTC)
    async with get_session_factory(request)() as session:
        rows = (
            await session.scalars(
                select(HomeBanner).where(HomeBanner.enabled.is_(True)).order_by(HomeBanner.id)
            )
        ).all()
    windows = [(row, utc(row.starts_at), utc(row.ends_at)) for row in rows]
    upcoming = [(row, start, end) for row, start, end in windows if end is None or end > now]
    targets = {target for row, _, _ in upcoming for target in row.audience_targets}
    matched = (
        await resolve_audience_service(request).matching_content_targets(user_id, targets)
        if targets
        else set()
    )
    visible = []
    boundaries = []
    for row, start, end in upcoming:
        if row.audience_targets and matched.isdisjoint(row.audience_targets):
            continue
        if start and start > now:
            boundaries.append(start)
            continue
        if end:
            boundaries.append(end)
        visible.append(BannerVisibleItem.model_validate(row, from_attributes=True))
    result = BannerVisibleList(banners=visible, next_change_at=min(boundaries, default=None))
    response = _ok(result.model_dump(mode="json"))
    response.headers["Cache-Control"] = "private, no-store"
    return response


async def home_banner_dismissals_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    async with get_session_factory(request)() as session:
        keys = await home_banner_dal.dismissed_banners(session, user_id)
    response = _ok({"dismissed": keys})
    response.headers["Cache-Control"] = "private, no-store"
    return response


async def home_banner_dismiss_route(request: web.Request) -> web.Response:
    user_id = _require_user_id(request)
    body = await parse_body_or_400(request, BannerDismissalBody)
    async with get_session_factory(request)() as session:
        await home_banner_dal.dismiss_banner(session, user_id, body.banner_key)
        await session.commit()
    return _ok(body.model_dump())


async def admin_home_banners_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    async with get_session_factory(request)() as session:
        rows = (await session.scalars(select(HomeBanner).order_by(HomeBanner.id.desc()))).all()
        items = [_admin_item(row) for row in rows]
    i18n = get_i18n(request)
    templates = {
        name: {
            lang: BannerText(
                title=i18n.gettext(lang, f"admin_banners_{name}_title"),
                body=i18n.gettext(lang, f"admin_banners_{name}_body"),
            )
            for lang in ("ru", "en")
        }
        for name in ("maintenance", "incident", "holiday")
        if i18n
    }
    return _ok(BannerAdminList(banners=items, templates=templates).model_dump(mode="json"))


async def admin_home_banner_save_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    body = await parse_body_or_400(request, BannerWrite)
    values = body.model_dump(exclude={"id", "revision", "audience_targets"})
    if body.audience_targets is not None:
        try:
            values["audience_targets"] = (
                await resolve_audience_service(request).validate_content_targets(
                    body.audience_targets
                )
                if body.audience_targets
                else []
            )
        except (AudienceNotFoundError, AudienceUnavailableError) as exc:
            return _error(400, "invalid_audience", str(exc))
    async with get_session_factory(request)() as session:
        if body.id is None:
            row = HomeBanner(**values)
            session.add(row)
            await session.flush()
        else:
            row = await session.scalar(
                update(HomeBanner)
                .where(HomeBanner.id == body.id, HomeBanner.revision == body.revision)
                .values(**values, revision=HomeBanner.revision + 1)
                .returning(HomeBanner)
            )
            if row is None:
                return _error(409, "banner_changed")
        result = _admin_item(row)
        await session.commit()
    return _ok(result.model_dump(mode="json"))


def setup_banner_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/home/banner-emoji/{emoji_id}", banner_emoji_route)
    register_contract(
        "banner_emoji_route",
        RouteContract(
            response_schema=BINARY_RESPONSE_SCHEMA,
            response_content_type="application/octet-stream",
            security=USER_SECURITY,
        ),
    )
    router.add_get("/api/home/banners", home_banners_route)
    router.add_get("/api/home/banner-dismissals", home_banner_dismissals_route)
    router.add_post("/api/home/banner-dismissals", home_banner_dismiss_route)
    router.add_get("/api/admin/home/banners", admin_home_banners_route)
    router.add_post("/api/admin/home/banners", admin_home_banner_save_route)
    register_contract(
        "home_banners_route",
        RouteContract(
            response_schema=ok_envelope_for(BannerVisibleList),
            models=(BannerVisibleList,),
            security=USER_SECURITY,
        ),
    )
    register_contract(
        "admin_home_banners_route",
        RouteContract(response_schema=ok_envelope_for(BannerAdminList), models=(BannerAdminList,)),
    )
    register_contract(
        "home_banner_dismissals_route",
        RouteContract(
            response_schema=ok_envelope_for(BannerDismissalList),
            models=(BannerDismissalList,),
            security=USER_SECURITY,
        ),
    )
    register_contract(
        "home_banner_dismiss_route",
        RouteContract(
            request_model=BannerDismissalBody,
            response_schema=ok_envelope_for(BannerDismissalBody),
            models=(BannerDismissalBody,),
            security=USER_SECURITY,
        ),
    )
    register_contract(
        "admin_home_banner_save_route",
        RouteContract(
            request_model=BannerWrite,
            response_schema=ok_envelope_for(BannerAdminItem),
            models=(BannerWrite, BannerAdminItem),
        ),
    )
