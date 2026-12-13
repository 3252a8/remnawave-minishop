from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ClientAudience(Base):
    __tablename__ = "broadcast_client_audiences"
    target: Mapped[str] = mapped_column(String(64), primary_key=True)


class SavedAudience(Base):
    __tablename__ = "marketing_saved_audiences"
    target: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    filters: Mapped[dict] = mapped_column(JSON)
