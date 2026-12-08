from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Survey(Base):
    __tablename__ = "surveys"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_key: Mapped[str] = mapped_column(String(36), unique=True)
    question: Mapped[str] = mapped_column(String(400))
    options: Mapped[list[str]] = mapped_column(JSON)
    questions: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    appearance: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    targets: Mapped[list[str]] = mapped_column(JSON)
    # SQL NULL preserves invitation-only surveys. An empty list means everyone.
    audience_targets: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    mode: Mapped[str] = mapped_column(String(8))
    benefit: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed: Mapped[bool] = mapped_column(default=False)
    hide_answered_banner: Mapped[bool] = mapped_column(server_default=true())


class SurveyRecipient(Base):
    __tablename__ = "survey_recipients"
    __table_args__ = (Index("ix_survey_recipients_user", "user_id", "survey_id"),)
    survey_id: Mapped[int] = mapped_column(
        ForeignKey("surveys.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    invited: Mapped[bool] = mapped_column(server_default=true())
    choice: Mapped[int | None]
    answers: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    voted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    promo_code: Mapped[str | None] = mapped_column(String(64))


class SurveyPromoDelivery(Base):
    __tablename__ = "survey_promo_deliveries"
    __table_args__ = (Index("ix_survey_promo_deliveries_pending", "next_attempt_at"),)
    promo_code_id: Mapped[int] = mapped_column(
        ForeignKey("promo_codes.promo_code_id", ondelete="CASCADE"), primary_key=True
    )
    channel: Mapped[str] = mapped_column(String(8), primary_key=True)
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
