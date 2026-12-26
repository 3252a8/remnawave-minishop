from typing import Annotated, Any, Literal

from aiohttp import web
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from bot.app.web.context import (
    get_bot_username,
    get_i18n,
    get_session_factory,
    get_settings,
    get_support_service,
)
from bot.app.web.http_contracts import HttpBodyModel
from bot.app.web.message_image_contracts import message_image_request_content
from bot.app.web.message_image_responses import message_image_response
from bot.app.web.request_parsing import (
    parse_body_or_400,
    parse_body_with_images_or_400,
)
from bot.app.web.route_contracts import (
    BINARY_RESPONSE_SCHEMA,
    BOOLEAN_SCHEMA,
    RouteContract,
    ok_envelope_for,
    ok_envelope_with,
    register_contract,
    schema_ref,
)
from bot.app.web.support_schemas import (
    AdminSupportMessageOut,
    AdminSupportStatsOut,
    AdminSupportTicketOut,
    AdminSupportTicketsCreateOut,
    AdminSupportUserOut,
    AdminSupportUserSnapshotOut,
    EmptyObjectOut,
    SupportCategoryOut,
    SupportMessageButtonOut,
    SupportTicketHelpArticleOut,
    SupportTicketOut,
    SupportTypingIn,
)
from bot.app.web.webapp.asset_paths import APP_ROOT
from bot.app.web.webapp.payloads import SupportCategory, SupportPriority, TicketSubjectString
from bot.services.audience_segmentation import (
    AudienceNotFoundError,
    AudienceUnavailableError,
    audience_target_user_id,
)
from bot.services.broadcast_personalization import (
    BroadcastUserContext,
    known_shortcodes,
    load_broadcast_contexts,
    render_broadcast_text,
    telegram_html_error,
    unknown_shortcodes,
)
from bot.services.message_image_service import (
    MessageImageError,
    load_message_image,
    prepare_support_message_images,
)
from bot.services.support_message_body import SupportBodyError
from bot.services.support_message_buttons import (
    MAX_SUPPORT_MESSAGE_BUTTONS,
    encode_support_buttons,
)
from bot.services.support_presence import is_support_typing, set_support_typing
from bot.services.support_service import AdminTicketRecipientPayload, TicketNotFound
from config.document_help import help_article_title
from db.dal import partner_dal, support_dal, user_dal
from db.models import SupportTicket, SupportTicketMessage, User

from .auth import (
    _require_admin_user_id,
)
from .broadcast import (
    _resolve_audience_service,
    _resolve_panel_service,
    _validate_broadcast_promo_codes,
)
from .broadcast_content import (
    BroadcastValidationError,
    broadcast_promo_codes,
    resolve_broadcast_buttons,
)
from .common import (
    _error,
    _ok,
)
from .schemas import AdminBroadcastButtonBody

# The transport cap only: the message cap counts visible characters and is
# applied after sanitizing, so markup does not eat into what an admin may say.
TicketBodyString = Annotated[str, StringConstraints(max_length=32000)]
AudienceTargetString = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]
_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
SignedInt64 = Annotated[int, Field(strict=True, ge=_INT64_MIN, le=_INT64_MAX)]
_USER_CHECK_CHUNK = 5000
_BUTTON_URL_PLACEHOLDER_ORIGIN = "https://placeholder.example"
_BUTTON_URL_PLACEHOLDER_TOKEN = "placeholder"
_PERSONALIZED_BUTTON_URL_ERRORS = frozenset({"button_url_required", "button_url_invalid"})


def _is_signed_int64(value: object) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool) and _INT64_MIN <= value <= _INT64_MAX
    )


def _button_url_for_template_validation(raw_url: str) -> str:
    codes = known_shortcodes(raw_url)
    if not codes:
        return raw_url
    url = raw_url.strip()
    for code in sorted(codes, key=len, reverse=True):
        token = f"{{{code}}}"
        if url.startswith(token):
            url = f"{_BUTTON_URL_PLACEHOLDER_ORIGIN}{url[len(token) :]}"
        url = url.replace(token, _BUTTON_URL_PLACEHOLDER_TOKEN)
    return url


class AdminTicketCreatePayload(HttpBodyModel):
    user_ids: list[SignedInt64] = Field(default_factory=list, max_length=500)
    targets: list[AudienceTargetString] = Field(default_factory=list, max_length=30)
    subject: TicketSubjectString
    category: SupportCategory = "other"
    priority: SupportPriority = "normal"
    body: TicketBodyString = ""
    body_format: Literal["text", "html"] = "text"
    buttons: list[AdminBroadcastButtonBody] = Field(
        default_factory=list, max_length=MAX_SUPPORT_MESSAGE_BUTTONS
    )

    @field_validator("subject")
    @classmethod
    def _strip_subject(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("empty_text")
        return stripped

    @field_validator("body")
    @classmethod
    def _strip_body(cls, value: str) -> str:
        return value.strip()


class AdminTicketReplyPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    body: TicketBodyString
    body_format: Literal["text", "html"] = "text"
    is_internal_note: bool = False
    # Buttons reach the customer, so an internal note never carries any; the
    # service drops them rather than the admin having to remember.
    buttons: list[AdminBroadcastButtonBody] = Field(
        default_factory=list, max_length=MAX_SUPPORT_MESSAGE_BUTTONS
    )

    @field_validator("body")
    @classmethod
    def _strip_body(cls, value: str) -> str:
        return value.strip()


class AdminTicketPatchPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["open", "awaiting_user", "awaiting_admin", "resolved", "closed"] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    category: SupportCategory | None = None
    assigned_admin_id: int | None = None


register_contract(
    "admin_support_tickets_route",
    RouteContract(
        response_schema=ok_envelope_with(
            {
                "tickets": {
                    "type": "array",
                    "items": schema_ref(AdminSupportTicketOut),
                },
                "plugin_categories": {"type": "array", "items": schema_ref(SupportCategoryOut)},
            }
        ),
        models=(
            SupportTicketHelpArticleOut,
            AdminSupportTicketOut,
            AdminSupportUserOut,
            EmptyObjectOut,
            SupportCategoryOut,
        ),
    ),
)
register_contract(
    "admin_support_ticket_create_route",
    RouteContract(
        request_content=message_image_request_content(AdminTicketCreatePayload, multiple=True),
        response_schema=ok_envelope_for(AdminSupportTicketsCreateOut),
        models=(
            AdminBroadcastButtonBody,
            AdminTicketCreatePayload,
            AdminSupportTicketsCreateOut,
            AdminSupportTicketOut,
            AdminSupportUserOut,
            SupportTicketHelpArticleOut,
            EmptyObjectOut,
        ),
    ),
)
register_contract(
    "admin_support_ticket_detail_route",
    RouteContract(
        response_schema=ok_envelope_with(
            {
                "ticket": schema_ref(AdminSupportTicketOut),
                "messages": {
                    "type": "array",
                    "items": schema_ref(AdminSupportMessageOut),
                },
                "user_snapshot": {
                    "oneOf": [
                        schema_ref(AdminSupportUserSnapshotOut),
                        schema_ref(EmptyObjectOut),
                    ]
                },
                "peer_typing": BOOLEAN_SCHEMA,
            }
        ),
        models=(
            AdminSupportMessageOut,
            SupportTicketHelpArticleOut,
            AdminSupportTicketOut,
            AdminSupportUserOut,
            AdminSupportUserSnapshotOut,
            EmptyObjectOut,
            SupportMessageButtonOut,
        ),
    ),
)
register_contract(
    "admin_support_ticket_reply_route",
    RouteContract(
        request_content=message_image_request_content(AdminTicketReplyPayload, multiple=True),
        response_schema=ok_envelope_with(
            {
                "ticket": schema_ref(SupportTicketOut),
                "message": schema_ref(AdminSupportMessageOut),
            }
        ),
        models=(
            AdminBroadcastButtonBody,
            AdminTicketReplyPayload,
            AdminSupportMessageOut,
            SupportMessageButtonOut,
            SupportTicketOut,
        ),
    ),
)
register_contract(
    "admin_message_image_route",
    RouteContract(
        response_schema=BINARY_RESPONSE_SCHEMA,
        response_content_type="image/webp",
    ),
)
register_contract(
    "admin_support_ticket_patch_route",
    RouteContract(
        request_model=AdminTicketPatchPayload,
        response_schema=ok_envelope_with({"ticket": schema_ref(SupportTicketOut)}),
        models=(AdminTicketPatchPayload, SupportTicketOut),
    ),
)
register_contract(
    "admin_support_ticket_read_route",
    RouteContract(response_schema=ok_envelope_with()),
)
register_contract(
    "admin_support_ticket_typing_route",
    RouteContract(
        request_model=SupportTypingIn,
        response_schema=ok_envelope_with(),
        models=(SupportTypingIn,),
    ),
)
register_contract(
    "admin_support_stats_route",
    RouteContract(
        response_schema=ok_envelope_with({"stats": schema_ref(AdminSupportStatsOut)}),
        query_parameters=(
            {
                "name": "include_partner_attention",
                "in": "query",
                "required": False,
                "description": "Include pending partner applications and payouts when set to 1.",
                "schema": {"type": "string", "enum": ["0", "1"], "default": "0"},
            },
        ),
        models=(AdminSupportStatsOut,),
    ),
)


def _invalid_request_payload_response(_exc: Exception) -> web.Response:
    return _error(400, "invalid_request", "Invalid request")


def _support_ticket_payload(ticket: SupportTicket) -> dict[str, Any]:
    return SupportTicketOut.from_orm_ticket(ticket).model_dump(mode="json")


def _help_article_payload(ticket: SupportTicket) -> dict[str, Any] | None:
    slug = ticket.__dict__.get("help_article")
    title = help_article_title(APP_ROOT, slug) if slug else None
    if not title:
        return None
    return SupportTicketHelpArticleOut(slug=str(slug), title=title).model_dump(mode="json")


def _user_display_name(user: User | None) -> str | None:
    if not user:
        return None
    name = " ".join(
        part.strip() for part in [user.first_name, user.last_name] if part and part.strip()
    ).strip()
    return name or user.username or user.email or str(user.user_id)


def _support_message_payload(
    message: SupportTicketMessage,
    *,
    authors: dict[int, Any] | None = None,
) -> dict[str, Any]:
    author = authors.get(message.author_user_id) if authors and message.author_user_id else None
    return AdminSupportMessageOut.from_orm_message(
        message,
        author_name=_user_display_name(author),
    ).model_dump(mode="json")


def _admin_support_user_payload(user: User | None) -> dict[str, Any]:
    if not user:
        return {}
    return AdminSupportUserOut.from_orm_user(user).model_dump(mode="json")


def _support_limit_offset(request: web.Request) -> tuple[int, int]:
    limit = max(1, min(100, int(request.query.get("limit", 25) or 25)))
    offset = max(0, int(request.query.get("offset", 0) or 0))
    return limit, offset


async def admin_support_tickets_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    limit, offset = _support_limit_offset(request)
    assigned_raw = request.query.get("assigned")
    assigned_admin_id = None
    if assigned_raw and assigned_raw not in {"all", "any"}:
        assigned_admin_id = int(assigned_raw)
    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        tickets = await support_dal.list_admin_tickets(
            session,
            status=request.query.get("status") or None,
            priority=request.query.get("priority") or None,
            category=request.query.get("category") or None,
            assigned_admin_id=assigned_admin_id,
            search=request.query.get("search") or None,
            sort=request.query.get("sort") or "updated_desc",
            limit=limit,
            offset=offset,
        )
    return _ok(
        {
            "tickets": [
                {
                    **_support_ticket_payload(ticket),
                    "user": _admin_support_user_payload(getattr(ticket, "user", None)),
                }
                for ticket in tickets
            ],
            "plugin_categories": SupportCategoryOut.plugin_options(),
        }
    )


async def _build_admin_ticket_recipients(
    request: web.Request,
    *,
    payload: AdminTicketCreatePayload,
    recipient_ids: list[int],
) -> list[AdminTicketRecipientPayload]:
    settings = get_settings(request)
    i18n = get_i18n(request)
    bot_username = get_bot_username(request)
    default_language = str(settings.DEFAULT_LANGUAGE or "en").strip() or "en"
    body_shortcodes = known_shortcodes(payload.body)
    button_shortcodes = set().union(
        *(known_shortcodes(str(button.url or "")) for button in payload.buttons)
    )
    needed = body_shortcodes | button_shortcodes

    contexts: dict[int, BroadcastUserContext] = {}
    languages: dict[int, str] = {}
    async_session_factory: sessionmaker = get_session_factory(request)
    if needed:
        async with async_session_factory() as session:
            contexts = await load_broadcast_contexts(
                session,
                settings,
                recipient_ids,
                needed,
                _resolve_panel_service(request),
            )
            await session.commit()
    elif payload.buttons:
        async with async_session_factory() as session:
            for start in range(0, len(recipient_ids), _USER_CHECK_CHUNK):
                chunk = recipient_ids[start : start + _USER_CHECK_CHUNK]
                rows = await session.execute(
                    select(User.user_id, User.language_code).where(User.user_id.in_(chunk))
                )
                for uid, lang_code in rows:
                    if lang_code:
                        languages[int(uid)] = str(lang_code).strip()

    def _language(uid: int) -> str:
        ctx = contexts.get(uid)
        return str(
            (ctx.language_code if ctx else None) or languages.get(uid) or default_language
        ).strip()

    def _render(template: str, uid: int, lang: str, *, escape: bool) -> str:
        return render_broadcast_text(
            template,
            contexts.get(uid),
            lang=lang,
            i18n=i18n,
            settings=settings,
            bot_username=bot_username,
            escape=escape,
        )

    encoded_button_cache: dict[tuple[str, int | None], str | None] = {}

    def _encoded_buttons(lang: str, uid: int) -> str | None:
        if not payload.buttons:
            return None
        cache_key = (lang, uid if button_shortcodes else None)
        if cache_key not in encoded_button_cache:
            resolved_for_recipient = []
            for button in payload.buttons:
                raw_url = str(button.url or "")
                has_shortcodes = bool(known_shortcodes(raw_url))
                candidate = (
                    button.model_copy(update={"url": _render(raw_url, uid, lang, escape=False)})
                    if has_shortcodes
                    else button
                )
                try:
                    resolved_for_recipient.extend(
                        resolve_broadcast_buttons(
                            [candidate],
                            settings=settings,
                            bot_username=bot_username,
                            language=lang,
                            i18n=i18n,
                        )
                    )
                except BroadcastValidationError as exc:
                    if has_shortcodes and exc.code in _PERSONALIZED_BUTTON_URL_ERRORS:
                        continue
                    raise
            encoded_button_cache[cache_key] = encode_support_buttons(resolved_for_recipient)
        return encoded_button_cache[cache_key]

    result: list[AdminTicketRecipientPayload] = []
    escape_body = payload.body_format == "html"
    for uid in recipient_ids:
        lang = _language(uid)
        rendered_body = (
            _render(payload.body, uid, lang, escape=escape_body)
            if body_shortcodes
            else payload.body
        )
        result.append(
            AdminTicketRecipientPayload(
                user_id=uid,
                body=rendered_body,
                body_format=payload.body_format,
                buttons=_encoded_buttons(lang, uid),
            )
        )
    return result


async def admin_support_ticket_create_route(request: web.Request) -> web.Response:
    admin_id = _require_admin_user_id(request)
    settings = get_settings(request)
    if not settings.support_settings.tickets_enabled:
        return _error(403, "support_tickets_disabled", "Support tickets are disabled")
    payload, uploads = await parse_body_with_images_or_400(
        request,
        AdminTicketCreatePayload,
        validation_error_response_factory=_invalid_request_payload_response,
    )
    try:
        images = await prepare_support_message_images(uploads)
    except MessageImageError as exc:
        return _error(400, exc.code, exc.detail)
    if not payload.user_ids and not payload.targets:
        return _error(400, "recipients_required", "Select a user or audience")
    if not payload.body and not images:
        return _error(400, "empty_text", "Message is empty")

    unknown = sorted(
        unknown_shortcodes(payload.body).union(
            *(unknown_shortcodes(str(button.url or "")) for button in payload.buttons)
        )
    )
    if unknown:
        return _error(400, "unknown_shortcode", ", ".join(unknown))
    if payload.body_format == "html":
        html_error = telegram_html_error(payload.body)
        if html_error:
            return _error(400, "invalid_telegram_html", html_error)

    resolved_buttons = []
    if payload.buttons:
        validation_buttons = [
            button.model_copy(
                update={"url": _button_url_for_template_validation(str(button.url or ""))}
            )
            if known_shortcodes(str(button.url or ""))
            else button
            for button in payload.buttons
        ]
        try:
            resolved_buttons = resolve_broadcast_buttons(
                validation_buttons,
                settings=settings,
                bot_username=get_bot_username(request),
                language=settings.DEFAULT_LANGUAGE,
                i18n=get_i18n(request),
            )
        except BroadcastValidationError as exc:
            return _error(400, exc.code, exc.detail)

    explicit_user_ids: list[int] = []
    for uid in payload.user_ids:
        if not _is_signed_int64(uid):
            return _error(400, "invalid_request", "Invalid request")
        if uid not in explicit_user_ids:
            explicit_user_ids.append(uid)
    group_targets: list[str] = []
    for raw_target in payload.targets:
        normalized = raw_target.strip().lower()
        target_user_id = audience_target_user_id(normalized)
        if target_user_id is not None:
            if not _is_signed_int64(target_user_id):
                return _error(400, "invalid_audience", normalized)
            if target_user_id not in explicit_user_ids:
                explicit_user_ids.append(target_user_id)
        elif normalized.startswith("user:"):
            return _error(400, "invalid_audience", normalized)
        elif normalized and normalized not in group_targets:
            group_targets.append(normalized)

    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        if resolved_buttons:
            promo_error = await _validate_broadcast_promo_codes(
                session, broadcast_promo_codes(resolved_buttons)
            )
            if promo_error is not None:
                return promo_error
        if explicit_user_ids:
            existing_ids: set[int] = set()
            for start in range(0, len(explicit_user_ids), _USER_CHECK_CHUNK):
                chunk = explicit_user_ids[start : start + _USER_CHECK_CHUNK]
                rows = await session.scalars(select(User.user_id).where(User.user_id.in_(chunk)))
                existing_ids.update(int(uid) for uid in rows)
            if len(existing_ids) != len(explicit_user_ids):
                return _error(404, "user_not_found", "User not found")

    group_user_ids: list[int] = []
    if group_targets:
        audience_service = _resolve_audience_service(request)
        try:
            group_user_ids = await audience_service.resolve_targets(group_targets)
        except AudienceNotFoundError as exc:
            return _error(400, "invalid_audience", str(exc) or group_targets[0])
        except AudienceUnavailableError as exc:
            return _error(403, "audience_unavailable", str(exc) or group_targets[0])

    recipient_ids = list(dict.fromkeys([*explicit_user_ids, *(int(uid) for uid in group_user_ids)]))
    if not recipient_ids:
        return _error(400, "no_recipients", "No matching recipients found")

    try:
        recipients = await _build_admin_ticket_recipients(
            request,
            payload=payload,
            recipient_ids=recipient_ids,
        )
    except BroadcastValidationError as exc:
        return _error(400, exc.code, exc.detail)

    try:
        created = await get_support_service(request).create_tickets_as_admin(
            admin_id,
            subject=payload.subject,
            category=payload.category,
            priority=payload.priority,
            recipients=recipients,
            images=images,
            audit_target=",".join(group_targets) if group_targets else None,
        )
    except SupportBodyError:
        return _error(400, "empty_text", "Message is empty")

    if not created:
        return _error(400, "no_recipients", "No matching recipients found")

    single_ticket = (
        {
            **_support_ticket_payload(created[0].ticket),
            "user": _admin_support_user_payload(created[0].user),
        }
        if len(created) == 1
        else None
    )
    return _ok(
        {
            "created_count": len(created),
            "ticket": single_ticket,
            "ticket_ids": [int(item.ticket.ticket_id) for item in created],
        }
    )


async def admin_support_ticket_detail_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    ticket_id = int(request.match_info["id"])
    async_session_factory: sessionmaker = get_session_factory(request)
    service = get_support_service(request)
    async with async_session_factory() as session:
        ticket, messages = await support_dal.get_ticket(session, ticket_id, include_internal=True)
        if not ticket:
            return _error(404, "not_found", "Ticket not found")
        user = await user_dal.get_user_by_id(session, ticket.user_id)
        snapshot = await service.build_user_snapshot(user, session=session) if user else {}
        author_ids = {m.author_user_id for m in messages if m.author_user_id is not None}
        authors = {}
        for author_id in author_ids:
            author = await user_dal.get_user_by_id(session, author_id)
            if author:
                authors[author_id] = author
    peer_typing = await is_support_typing(get_settings(request), ticket_id, "user")
    return _ok(
        {
            "ticket": {
                **_support_ticket_payload(ticket),
                "user": _admin_support_user_payload(user),
                "help_article": _help_article_payload(ticket),
            },
            "messages": [_support_message_payload(m, authors=authors) for m in messages],
            "user_snapshot": snapshot,
            "peer_typing": peer_typing,
        }
    )


async def _personalize_reply_body(
    request: web.Request,
    *,
    text: str,
    recipient_id: int,
) -> tuple[str, str]:
    """Substitute shortcodes for the ticket owner, and report their language.

    A ticket has exactly one recipient, so unlike a broadcast the reply is
    rendered once and *stored* rendered: the admin and the customer must be
    looking at the same message, and a link resolved months later would point
    somewhere else.
    """

    settings = get_settings(request)
    needed = known_shortcodes(text)
    contexts = {}
    if needed:
        async_session_factory: sessionmaker = get_session_factory(request)
        async with async_session_factory() as session:
            contexts = await load_broadcast_contexts(
                session,
                settings,
                [recipient_id],
                needed,
                _resolve_panel_service(request),
            )
            await session.commit()
    ctx = contexts.get(recipient_id)
    language = str(
        (ctx.language_code if ctx else None) or settings.DEFAULT_LANGUAGE or "en"
    ).strip()
    if not needed:
        return text, language
    return (
        render_broadcast_text(
            text,
            ctx,
            lang=language,
            i18n=get_i18n(request),
            settings=settings,
            bot_username=get_bot_username(request),
            escape=True,
        ),
        language,
    )


async def admin_support_ticket_reply_route(request: web.Request) -> web.Response:
    admin_id = _require_admin_user_id(request)
    ticket_id = int(request.match_info["id"])
    payload, uploads = await parse_body_with_images_or_400(
        request,
        AdminTicketReplyPayload,
        validation_error_response_factory=_invalid_request_payload_response,
    )
    try:
        images = await prepare_support_message_images(uploads)
    except MessageImageError as exc:
        return _error(400, exc.code, exc.detail)
    if not payload.body and not images:
        return _error(400, "empty_text", "Message is empty")
    unknown = sorted(unknown_shortcodes(payload.body))
    if unknown:
        return _error(400, "unknown_shortcode", ", ".join(unknown))
    if payload.body_format == "html":
        html_error = telegram_html_error(payload.body)
        if html_error:
            return _error(400, "invalid_telegram_html", html_error)

    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        ticket_row = await session.get(SupportTicket, ticket_id)
        if ticket_row is None:
            return _error(404, "not_found", "Ticket not found")
        recipient_id = int(ticket_row.user_id)

    body, language = await _personalize_reply_body(
        request,
        text=payload.body,
        recipient_id=recipient_id,
    )
    encoded_buttons: str | None = None
    if payload.buttons and not payload.is_internal_note:
        try:
            encoded_buttons = encode_support_buttons(
                resolve_broadcast_buttons(
                    payload.buttons,
                    settings=get_settings(request),
                    bot_username=get_bot_username(request),
                    language=language,
                    i18n=get_i18n(request),
                )
            )
        except BroadcastValidationError as exc:
            return _error(400, exc.code, exc.detail)

    try:
        ticket, message = await get_support_service(request).reply_as_admin(
            admin_id,
            ticket_id,
            body,
            is_internal_note=payload.is_internal_note,
            body_format=payload.body_format,
            buttons=encoded_buttons,
            images=images,
        )
    except SupportBodyError:
        return _error(400, "empty_text", "Message is empty")
    except TicketNotFound:
        return _error(404, "not_found", "Ticket not found")
    async with async_session_factory() as session:
        admin = await user_dal.get_user_by_id(session, admin_id)
    await set_support_typing(get_settings(request), ticket_id, "admin", typing=False)
    return _ok(
        {
            "ticket": _support_ticket_payload(ticket),
            "message": _support_message_payload(
                message, authors={admin_id: admin} if admin else {}
            ),
        }
    )


async def admin_message_image_route(request: web.Request) -> web.StreamResponse:
    _require_admin_user_id(request)
    image_id = str(request.match_info["image_id"]).lower()
    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        image = await load_message_image(session, image_id)
    if image is None:
        raise web.HTTPNotFound()
    return await message_image_response(image)


async def admin_support_ticket_patch_route(request: web.Request) -> web.Response:
    admin_id = _require_admin_user_id(request)
    ticket_id = int(request.match_info["id"])
    payload = await parse_body_or_400(
        request,
        AdminTicketPatchPayload,
        validation_error_response_factory=_invalid_request_payload_response,
    )
    updates = payload.model_dump(exclude_unset=True)
    try:
        if updates.get("status") == "closed":
            ticket = await get_support_service(request).close_ticket(admin_id, ticket_id)
            updates.pop("status", None)
            if updates:
                ticket = await get_support_service(request)._update_and_audit(
                    admin_id,
                    ticket_id,
                    **updates,
                )
        else:
            ticket = await get_support_service(request)._update_and_audit(
                admin_id,
                ticket_id,
                **updates,
            )
    except TicketNotFound:
        return _error(404, "not_found", "Ticket not found")
    return _ok({"ticket": _support_ticket_payload(ticket)})


async def admin_support_ticket_read_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    ticket_id = int(request.match_info["id"])
    await get_support_service(request).mark_read_as_admin(ticket_id)
    return _ok({})


async def admin_support_ticket_typing_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    ticket_id = int(request.match_info["id"])
    payload = await parse_body_or_400(
        request,
        SupportTypingIn,
        validation_error_response_factory=_invalid_request_payload_response,
    )
    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        if await session.get(SupportTicket, ticket_id) is None:
            return _error(404, "not_found", "Ticket not found")
    await set_support_typing(get_settings(request), ticket_id, "admin", typing=payload.typing)
    return _ok({})


async def admin_support_stats_route(request: web.Request) -> web.Response:
    _require_admin_user_id(request)
    async_session_factory: sessionmaker = get_session_factory(request)
    async with async_session_factory() as session:
        stats = await support_dal.admin_stats(session)
        if request.query.get("include_partner_attention") == "1":
            attention = await partner_dal.attention_counts(session)
            stats = {**stats, "partner_attention_total": attention["total"]}
    return _ok({"stats": stats})
