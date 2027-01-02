"""A shop with a fake panel on real PostgreSQL, for the tests of shared access."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.services import family_access
from bot.services.account_checkout_merge import merge_confirmed_accounts
from bot.services.family_access import FamilyAccessError
from bot.services.family_access_worker import family_access_tick
from bot.services.subscription_service_impl.core import SubscriptionService
from config.settings import get_settings
from config.tariffs_config import TariffsConfig
from db.dal import subscription_dal
from db.family_models import FamilyMember
from db.models import Subscription, User

URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
needs_postgres = pytest.mark.skipif(not URL, reason="Disposable PostgreSQL URL is required")

OWNER, MOM, FRIEND, FATHER = 101, 102, 103, 104
MAIN, PREMIUM = str(uuid.uuid4()), str(uuid.uuid4())


def _catalog() -> TariffsConfig:
    def tariff(key: str, devices: int, people: int) -> dict[str, Any]:
        return {
            "key": key,
            "names": {"en": key},
            "descriptions": {"en": ""},
            "billing_model": "period",
            "monthly_gb": 0,
            "prices_rub": {"1": 200},
            "prices_stars": {"1": 100},
            "enabled_periods": [1],
            "squad_uuids": [MAIN],
            "premium_squad_uuids": [PREMIUM],
            "premium_monthly_gb": 65,
            "hwid_device_limit": devices,
            "family_members": people,
        }

    return TariffsConfig.model_validate(
        {
            "default_tariff": "basic",
            "tariffs": [
                tariff("basic", 5, 2),
                tariff("plus", 10, 4),
                tariff("lite", 1, 0),
                {
                    "key": "packs",
                    "names": {"en": "packs"},
                    "descriptions": {"en": ""},
                    "billing_model": "traffic",
                    "squad_uuids": [MAIN],
                    "traffic_packages": {"rub": [{"gb": 10, "price": 50}]},
                },
            ],
        }
    )


class FakePanel:
    """Keeps profiles in memory and answers like Remnawave."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self.available = True
        # Profiles the panel refuses to change.
        self.broken: set[str] = set()

    async def create_panel_user(self, **kwargs: Any) -> dict[str, Any]:
        reference = str(uuid.uuid4())
        self.users[reference] = {
            "uuid": reference,
            "shortUuid": reference[:8],
            "username": kwargs["username_on_panel"],
            "status": "ACTIVE",
            "expireAt": kwargs["expire_at"].isoformat(),
            "hwidDeviceLimit": kwargs["hwid_device_limit"],
            "trafficLimitBytes": kwargs["default_traffic_limit_bytes"],
            "trafficLimitStrategy": kwargs["default_traffic_limit_strategy"],
            "activeInternalSquads": [{"uuid": item} for item in kwargs["specific_squad_uuids"]],
            "externalSquadUuid": None,
            "telegramId": kwargs["telegram_id"],
            "description": kwargs["description"],
            "tag": kwargs["tag"],
        }
        return {"response": dict(self.users[reference])}

    async def update_user_details_on_panel(
        self, reference: str, payload: dict[str, Any], **_: Any
    ) -> dict[str, Any] | None:
        if not self.available or reference in self.broken:
            return None
        user = self.users[reference]
        for key, value in payload.items():
            if key == "activeInternalSquads":
                value = [{"uuid": item} for item in value]
            user[key] = value
        return dict(user)

    async def get_user_by_uuid(self, reference: str, **_: Any) -> dict[str, Any] | None:
        return dict(self.users[reference]) if reference in self.users else None

    async def get_users_by_filter(self, **_: Any) -> list[dict[str, Any]]:
        return []

    def squads(self, reference: str) -> set[str]:
        return {item["uuid"] for item in self.users[reference]["activeInternalSquads"]}


class FamilyShop:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory
        self.panel = FakePanel()
        settings = get_settings().model_copy(
            update={
                "FAMILY_ACCESS_ENABLED": True,
                "FAMILY_ACCESS_INVITE_DAYS": 3,
                "FAMILY_ACCESS_CHOICE_DAYS": 7,
                "REDIS_URL": "",
            }
        )
        # A class of its own: the shop of these tests must not change the settings of others.
        catalog = _catalog()
        settings.__class__ = type(
            "ShopSettings", (type(settings),), {"tariffs_config": property(lambda _self: catalog)}
        )
        self.service = SubscriptionService(settings, self.panel, None, None)  # type: ignore[arg-type]

    async def run(self, action: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
        async with self.factory() as session:
            result = await action(session)
            await session.commit()
            return result

    async def subscribe(
        self, user_id: int, tariff: str, days: int, provider: str = "platega"
    ) -> None:
        end_at = datetime.now(UTC) + timedelta(days=days)
        reference = str(uuid.uuid4())
        devices = {"basic": 5, "plus": 10, "lite": 1}[tariff]
        self.panel.users[reference] = {
            "uuid": reference,
            "shortUuid": reference[:8],
            "status": "ACTIVE",
            "expireAt": end_at.isoformat(),
            "hwidDeviceLimit": devices,
            "trafficLimitBytes": 0,
            "activeInternalSquads": [{"uuid": MAIN}, {"uuid": PREMIUM}],
            "telegramId": user_id,
        }

        async def add(session: AsyncSession) -> None:
            user = await session.get(User, user_id)
            assert user is not None
            user.panel_user_uuid = reference
            session.add(
                Subscription(
                    user_id=user_id,
                    panel_user_uuid=reference,
                    panel_subscription_uuid=reference[:8],
                    start_date=datetime.now(UTC),
                    end_date=end_at,
                    is_active=True,
                    status_from_panel="ACTIVE",
                    provider=provider,
                    tariff_key=tariff,
                    hwid_device_limit=devices,
                )
            )

        await self.run(add)

    async def invite(
        self, name: str, devices: int, *, premium: bool = False, used: int = 1
    ) -> FamilyMember:
        return await self.run(
            lambda s: family_access.invite(
                s,
                self.service,
                OWNER,
                name=name,
                devices=devices,
                share_premium=premium,
                occupied=used,
            )
        )

    async def join(self, member: FamilyMember, user_id: int) -> FamilyMember:
        return await self.run(
            lambda s: family_access.accept(
                s, self.service, token=str(member.token), user_id=user_id
            )
        )

    async def active(self, user_id: int) -> Subscription | None:
        return await self.run(
            lambda s: subscription_dal.get_active_subscription_by_user_id(s, user_id)
        )

    async def need(self, user_id: int) -> Subscription:
        sub = await self.active(user_id)
        assert sub is not None
        return sub

    async def profile(self, user_id: int) -> dict[str, Any]:
        profile: dict[str, Any] = self.panel.users[str((await self.need(user_id)).panel_user_uuid)]
        return profile

    async def member(self, member_id: int) -> FamilyMember:
        found = await self.run(lambda s: s.get(FamilyMember, member_id))
        assert found is not None
        return found

    async def edit(self, user_id: int, **values: Any) -> None:
        async def apply(session: AsyncSession) -> None:
            sub = await session.scalar(
                select(Subscription)
                .where(Subscription.user_id == user_id)
                .order_by(Subscription.subscription_id.desc())
                .limit(1)
            )
            assert sub is not None
            for key, value in values.items():
                setattr(sub, key, value)

        await self.run(apply)

    async def merge(self, source: int, target: int) -> None:
        async def apply(session: AsyncSession) -> None:
            user = await session.get(User, source)
            assert user is not None
            user.telegram_id = None
            await session.flush()
            await merge_confirmed_accounts(
                self.service,
                session,
                source_user_id=source,
                target_user_id=target,
                reason="test",
                send_user_email=False,
            )

        await self.run(apply)

    async def tick(self, *, full: bool = False) -> None:
        await family_access_tick(self.factory, self.service, full=full)


@asynccontextmanager
async def _shop() -> AsyncIterator[FamilyShop]:
    schema = "family_" + uuid.uuid4().hex
    admin = create_async_engine(URL)
    async with admin.begin() as connection:
        await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(URL, connect_args={"server_settings": {"search_path": schema}})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(User.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory.begin() as session:
            session.add_all(
                [User(user_id=item, telegram_id=item) for item in (OWNER, MOM, FRIEND, FATHER)]
            )
        yield FamilyShop(factory)
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin.dispose()


def check(scenario: Callable[[FamilyShop], Awaitable[None]]) -> None:
    async def run() -> None:
        async with _shop() as shop:
            await scenario(shop)

    asyncio.run(run())


def code(error: pytest.ExceptionInfo[FamilyAccessError]) -> str:
    return str(error.value.code)
