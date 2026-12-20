"""Save the editable message before audience expansion and survey composition."""

from datetime import UTC, datetime
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.message_image_service import PreparedMessageImage, persist_message_image
from db.broadcast_models import AdminBroadcast
from db.dal import broadcast_dal

from .schemas import AdminBroadcastBody


async def lock_draft(
    session: AsyncSession, actor_id: int, body: AdminBroadcastBody
) -> AdminBroadcast | None:
    if body.draft_id is None or body.draft_updated_at is None:
        return None
    item = await broadcast_dal.get_broadcast(session, body.draft_id, for_update=True)
    if (
        item is None
        or item.status not in broadcast_dal.DRAFT_STATUSES
        or item.created_by_admin_id != actor_id
    ):
        return None
    revision = cast(datetime, item.updated_at)
    if revision.tzinfo is None:
        revision = revision.replace(tzinfo=UTC)
    return item if revision == body.draft_updated_at else None


async def save_draft(
    session: AsyncSession,
    actor_id: int,
    body: AdminBroadcastBody,
    language: str,
    exclude_blocked: bool,
    image: PreparedMessageImage | None,
) -> AdminBroadcast | None:
    if body.draft_id is None:
        item = AdminBroadcast(created_by_admin_id=actor_id, is_visible=False)
    else:
        existing = await lock_draft(session, actor_id, body)
        if existing is None:
            return None
        item = existing
    stored = await persist_message_image(session, image)
    texts = dict(body.texts)
    subjects = dict(body.email_subjects)
    if body.text:
        texts.setdefault(language, body.text)
    if body.email_subject:
        subjects.setdefault(language, body.email_subject)
    targets = body.targets or [str(body.target)]
    now = datetime.now(UTC)
    # Both draft states are excluded from worker claims, even after the chosen time.
    values = {
        "status": "draft_scheduled" if body.scheduled_at else "draft",
        "target": targets[0],
        "targets": targets,
        "channels": body.channels,
        "exclude_blocked_telegram": exclude_blocked,
        "texts": texts,
        "email_subjects": subjects,
        "buttons": [button.model_dump(mode="json") for button in body.buttons],
        "image_id": stored.image_id if stored is not None else None,
        "survey_id": body.survey_id,
        "scheduled_at": body.scheduled_at or now,
        "updated_at": now,
    }
    for key, value in values.items():
        setattr(item, key, value)
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item
