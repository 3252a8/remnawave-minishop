import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from .lknpd_client import LknpdApiError, LknpdClient, PaymentType

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LknpdIncome:
    """Outcome of one income registration.

    ``registered`` tells a confirmed registration apart from a failure even when
    the service confirms the income without returning a receipt UUID.
    """

    registered: bool
    receipt_uuid: str | None = None


class LknpdService:
    def __init__(
        self,
        inn: str | None,
        password: str | None,
        api_url: str = "https://lknpd.nalog.ru/api",
    ) -> None:
        self.inn = inn.strip() if inn else None
        self.password = password
        self.configured = bool(self.inn and self.password)
        self._client = LknpdClient(base_url=api_url) if self.configured else None
        self._auth_lock = asyncio.Lock()

        if not self.configured:
            logger.warning("LKNPD credentials are missing. Receipt sending disabled.")

    async def _ensure_authenticated(self) -> bool:
        if not self._client or not self.inn or not self.password:
            return False

        async with self._auth_lock:
            if self._client.is_authenticated:
                return True

            try:
                await self._client.authenticate(self.inn, self.password)
                return True
            except LknpdApiError:
                logger.exception("LKNPD authentication failed.")
                return False

    async def register_income(
        self,
        *,
        item_name: str,
        amount: float,
        quantity: float = 1.0,
        operation_time: datetime | None = None,
    ) -> LknpdIncome:
        if not self.configured:
            return LknpdIncome(registered=False)
        if not await self._ensure_authenticated():
            return LknpdIncome(registered=False)

        client = self._client
        if client is None:
            return LknpdIncome(registered=False)

        try:
            receipt_uuid = await client.create_income(
                name=item_name,
                amount=amount,
                quantity=quantity,
                payment_type=PaymentType.WIRE,
                operation_time=operation_time,
            )
        except LknpdApiError:
            logger.exception("Failed to create LKNPD receipt.")
            return LknpdIncome(registered=False)
        if not receipt_uuid:
            logger.info("LKNPD receipt created without a UUID in response.")
        return LknpdIncome(
            registered=True,
            receipt_uuid=receipt_uuid if isinstance(receipt_uuid, str) else None,
        )

    async def create_income_receipt(
        self,
        *,
        item_name: str,
        amount: float,
        quantity: float = 1.0,
        operation_time: datetime | None = None,
    ) -> str | None:
        income = await self.register_income(
            item_name=item_name,
            amount=amount,
            quantity=quantity,
            operation_time=operation_time,
        )
        return income.receipt_uuid

    async def close(self) -> None:
        return None
