"""User-chosen device labels, keyed by the opaque device token (never the raw HWID)."""

from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.device_models import AdminDeviceNote, UserDeviceName
from db.models import User


async def get_device_names(session: AsyncSession, user_id: int) -> dict[str, str]:
    result = await session.execute(
        select(UserDeviceName.device_token, UserDeviceName.name).where(
            UserDeviceName.user_id == user_id
        )
    )
    return {str(token): str(name) for token, name in result.all()}


async def set_device_name(
    session: AsyncSession, user_id: int, device_token: str, name: str
) -> None:
    """Store a label for the device; an empty ``name`` restores the default one."""
    await session.execute(select(User.user_id).where(User.user_id == user_id).with_for_update())
    if not name:
        await session.execute(
            delete(UserDeviceName).where(
                UserDeviceName.user_id == user_id,
                UserDeviceName.device_token == device_token,
            )
        )
        return
    now = datetime.now(UTC)
    statement = insert(UserDeviceName).values(
        user_id=user_id,
        device_token=device_token,
        name=name,
        created_at=now,
        updated_at=now,
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[UserDeviceName.user_id, UserDeviceName.device_token],
            set_={"name": statement.excluded.name, "updated_at": statement.excluded.updated_at},
        )
    )


async def merge_owner(session: AsyncSession, source_user_id: int, target_user_id: int) -> None:
    """Move labels to the surviving account; its own label wins for a shared device."""
    for model in (UserDeviceName, AdminDeviceNote):
        target_tokens = select(model.device_token).where(model.user_id == target_user_id)
        await session.execute(
            delete(model).where(
                model.user_id == source_user_id,
                model.device_token.in_(target_tokens),
            )
        )
        await session.execute(
            update(model).where(model.user_id == source_user_id).values(user_id=target_user_id)
        )


async def get_device_notes(session: AsyncSession, user_id: int) -> dict[str, str]:
    rows = await session.execute(
        select(AdminDeviceNote.device_token, AdminDeviceNote.note).where(
            AdminDeviceNote.user_id == user_id
        )
    )
    return {str(token): str(note) for token, note in rows}


async def set_device_note(session: AsyncSession, user_id: int, token: str, note: str) -> None:
    if not note:
        await session.execute(
            delete(AdminDeviceNote).where(
                AdminDeviceNote.user_id == user_id, AdminDeviceNote.device_token == token
            )
        )
        return
    stmt = insert(AdminDeviceNote).values(user_id=user_id, device_token=token, note=note)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[AdminDeviceNote.user_id, AdminDeviceNote.device_token],
            set_={"note": stmt.excluded.note},
        )
    )
