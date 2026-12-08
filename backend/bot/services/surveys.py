"""Vote membership, delivery and benefit are settled in one database transaction."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.http_contracts import HttpBodyModel
from bot.services.audience_segmentation import AudienceSegmentationService, ContentAudienceTargets
from bot.services.promo_code_service import PromoCodeService
from bot.services.promo_effects import PromoEffects, validate_effects
from bot.services.reward_service import (
    GIB,
    Reward,
    RewardBalanceUnavailable,
    RewardDeliveryStatus,
    delivery_status,
    grant_reward,
)
from config.settings import Settings
from db.broadcast_models import AdminBroadcast
from db.dal import broadcast_dal, reward_dal, survey_dal, user_dal
from db.models import User
from db.survey_models import Survey, SurveyPromoDelivery, SurveyRecipient

Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class SurveyQuestion(HttpBodyModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
    options: list[Option] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def unique_options(self) -> Self:
        if len({opt.casefold() for opt in self.options}) != len(self.options):
            raise ValueError("duplicate_survey_options")
        return self


class SurveyAppearance(HttpBodyModel):
    tone: Literal["info", "success", "warning", "danger"] = "info"
    color: str = Field(default="", pattern=r"^(?:#[a-fA-F0-9]{6})?$")
    icon: str = Field(default="", max_length=32)
    customEmojiId: str = Field(default="", pattern=r"^(?:[0-9]{1,20})?$")


def survey_questions(survey: Survey) -> list[dict]:
    return survey.questions or [{"question": survey.question, "options": survey.options}]


def previous_answers(row: SurveyRecipient | None) -> list[int]:
    if row is None:
        return []
    return list(row.answers or ([row.choice] if row.choice is not None else []))


class SurveyBody(HttpBodyModel):
    request_key: UUID
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
    options: list[Option] = Field(min_length=2, max_length=4)
    questions: list[SurveyQuestion] = Field(default_factory=list, max_length=20)
    appearance: SurveyAppearance = Field(default_factory=SurveyAppearance)
    targets: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=30
    )
    audience_targets: ContentAudienceTargets | None = None
    mode: Literal["none", "instant", "promo"] = "none"
    days: int = Field(default=0, ge=0, le=36500)
    regular_gb: float = Field(default=0, ge=0, le=1_000_000, multiple_of=0.001)
    premium_gb: float = Field(default=0, ge=0, le=1_000_000, multiple_of=0.001)

    amount_minor: int = Field(default=0, ge=0, le=10**15)
    currency: str = Field(default="", pattern=r"^(?:[A-Z]{3})?$")
    hide_answered_banner: bool = True

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if self.targets and self.audience_targets is not None:
            raise ValueError("invalid_audience")
        if len({o.casefold() for o in self.options}) != len(self.options):
            raise ValueError("duplicate_survey_options")
        if bool(self.amount_minor) != bool(self.currency) or (
            self.amount_minor and self.mode != "instant"
        ):
            raise ValueError("invalid_survey_balance")
        if (self.mode != "none") != bool(
            self.days or self.regular_gb or self.premium_gb or self.amount_minor
        ):
            raise ValueError("invalid_survey_reward")
        if self.mode == "promo":
            validate_effects(
                PromoEffects(
                    bonus_days=self.days,
                    regular_traffic_gb=self.regular_gb,
                    premium_traffic_gb=self.premium_gb,
                )
            )
        if self.mode == "instant":
            Reward(
                days=self.days,
                regular_bytes=round(self.regular_gb * GIB),
                premium_bytes=round(self.premium_gb * GIB),
                amount_minor=self.amount_minor,
            )
        return self


class SurveyEditBody(SurveyBody):
    survey_id: int = Field(ge=1)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class SurveyAudienceBody(HttpBodyModel):
    survey_id: int = Field(ge=1)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    audience_targets: ContentAudienceTargets | None
    hide_answered_banner: bool | None = None


def definition(body: SurveyBody, settings: Settings) -> dict:
    benefit: dict[str, int | float | str] = {
        "days": body.days,
        "regular_gb": body.regular_gb,
        "premium_gb": body.premium_gb,
    }
    if body.amount_minor:
        if (
            not settings.balance_settings.enabled
            or body.currency != settings.balance_settings.currency
        ):
            raise ValueError("survey_balance_unavailable")
        benefit.update(amount_minor=body.amount_minor, currency=body.currency)
    return {
        "question": body.questions[0].question if len(body.questions) == 1 else body.question,
        "options": body.questions[0].options if body.questions else body.options,
        "questions": [q.model_dump() for q in body.questions]
        or [{"question": body.question, "options": body.options}],
        "appearance": body.appearance.model_dump(),
        "mode": body.mode,
        "benefit": benefit,
    }


def survey_revision(survey: Survey, *, include_banner: bool = True) -> str:
    # JSON numbers with equal values may reload as integers after a no-op ORM update.
    benefit = {
        **survey.benefit,
        "regular_gb": float(survey.benefit.get("regular_gb", 0)),
        "premium_gb": float(survey.benefit.get("premium_gb", 0)),
    }
    data = [
        survey.question,
        survey_questions(survey),
        survey.appearance or {},
        survey.mode,
        benefit,
    ]
    if survey.audience_targets is not None:
        data.append(survey.audience_targets)
    if include_banner and survey.hide_answered_banner:
        data.append({"hide_answered_banner": True})
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


async def attached_surveys(session: AsyncSession, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    return set(
        await session.scalars(
            select(AdminBroadcast.survey_id).where(AdminBroadcast.survey_id.in_(ids)).distinct()
        )
    )


async def edit_survey(session: AsyncSession, settings: Settings, body: SurveyEditBody) -> Survey:
    survey = await session.get(Survey, body.survey_id, with_for_update=True, populate_existing=True)
    if survey is None:
        raise ValueError("survey_unavailable")
    if (
        body.targets
        or survey.targets
        or survey.audience_targets is not None
        or survey.closed
        or await attached_surveys(session, [survey.id])
        or await session.scalar(
            select(SurveyRecipient.user_id).where(SurveyRecipient.survey_id == survey.id).limit(1)
        )
        is not None
    ):
        raise ValueError("survey_in_use")
    values = definition(body, settings)
    values["audience_targets"] = body.audience_targets
    if "hide_answered_banner" in body.model_fields_set:
        values["hide_answered_banner"] = body.hide_answered_banner
    if survey_revision(survey) != body.revision:
        if all(getattr(survey, key) == value for key, value in values.items()):
            return survey
        raise ValueError("survey_changed")
    for key, value in values.items():
        setattr(survey, key, value)
    await session.flush()
    return survey


async def edit_survey_audience(session: AsyncSession, body: SurveyAudienceBody) -> Survey:
    survey = await session.get(Survey, body.survey_id, with_for_update=True, populate_existing=True)
    if survey is None:
        raise ValueError("survey_unavailable")
    banner_changed = (
        body.hide_answered_banner is not None
        and survey.hide_answered_banner != body.hide_answered_banner
    )
    if survey_revision(survey) != body.revision and (
        survey.audience_targets != body.audience_targets or banner_changed
    ):
        raise ValueError("survey_changed")
    survey.audience_targets = body.audience_targets
    if body.hide_answered_banner is not None:
        survey.hide_answered_banner = body.hide_answered_banner
    await session.flush()
    return survey


async def publish(
    session: AsyncSession, settings: Settings, actor: int, body: SurveyBody, recipients: list[int]
) -> Survey:
    values = {
        **definition(body, settings),
        "request_key": str(body.request_key),
        "targets": body.targets,
        "audience_targets": body.audience_targets,
        "hide_answered_banner": body.hide_answered_banner,
    }
    survey = await session.scalar(
        insert(Survey)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["request_key"])
        .returning(Survey)
    )
    if survey is None:
        existing = await session.scalar(
            select(Survey).where(Survey.request_key == str(body.request_key))
        )
        if existing is None:
            raise ValueError("survey_request_conflict")
        previous = {key: getattr(existing, key) for key in values}
        previous.update(
            questions=survey_questions(existing),
            appearance=existing.appearance or SurveyAppearance().model_dump(),
        )
        if "hide_answered_banner" not in body.model_fields_set:
            previous.pop("hide_answered_banner")
            values.pop("hide_answered_banner")
        if previous != values:
            raise ValueError("survey_request_conflict")
        return existing
    if not body.targets:
        await session.commit()
        return survey
    await enroll_recipients(session, survey.id, recipients)
    # Older clients publish to an audience directly; the catalog editor only saves a definition.
    await broadcast_dal.create_broadcast(
        session,
        actor_id=actor,
        target=f"survey:{survey.id}",
        user_ids=recipients,
        channels=["telegram"],
        exclude_blocked_telegram=True,
        texts={settings.DEFAULT_LANGUAGE: escape(survey.question)},
        email_subjects={},
        buttons=survey_buttons(survey),
        scheduled_at=datetime.now(UTC),
        is_visible=True,
    )
    return survey


def survey_buttons(survey: Survey, start_labels: dict[str, str] | None = None) -> list[dict]:
    if len(survey_questions(survey)) > 1:
        return [
            {
                "kind": "survey_vote",
                "label": "▶",
                "labels": start_labels or {},
                "section": f"{survey.id}:start",
            }
        ]
    return [
        {"kind": "survey_vote", "label": o, "section": f"{survey.id}:{i}"}
        for i, o in enumerate(survey_questions(survey)[0]["options"])
    ]


async def enroll_recipients(session: AsyncSession, survey_id: int, recipients: list[int]) -> None:
    for offset in range(0, len(recipients), 400):
        ids = (
            await session.scalars(
                select(User.user_id)
                .where(
                    User.is_banned.is_(False), User.user_id.in_(recipients[offset : offset + 400])
                )
                .order_by(User.user_id)
                .with_for_update(read=True, key_share=True)
            )
        ).all()
        if ids:
            await session.execute(
                insert(SurveyRecipient)
                .values([{"survey_id": survey_id, "user_id": uid, "invited": True} for uid in ids])
                .on_conflict_do_update(
                    index_elements=["survey_id", "user_id"],
                    set_={"invited": True},
                    where=SurveyRecipient.invited.is_(False),
                )
            )


def visible_to(
    survey: Survey, recipient: SurveyRecipient | None, matched_targets: set[str]
) -> bool:
    if recipient is not None and recipient.invited:
        return True
    targets = survey.audience_targets
    return targets is not None and (not targets or not matched_targets.isdisjoint(targets))


async def available_surveys(
    session: AsyncSession,
    audience_service: AudienceSegmentationService,
    user_id: int,
    survey_id: int | None = None,
    *,
    include_closed: bool = False,
    banners_only: bool = False,
) -> list[tuple[Survey, SurveyRecipient | None]]:
    rows = await survey_dal.candidates(
        session, user_id, survey_id, include_closed=include_closed, banners_only=banners_only
    )
    matched = await audience_service.matching_content_targets(
        user_id,
        {
            target
            for survey, recipient in rows
            if recipient is None or not recipient.invited
            for target in survey.audience_targets or []
        },
    )
    return [(s, row) for s, row in rows if visible_to(s, row, matched)][:50]


@dataclass(frozen=True, slots=True)
class VoteReceipt:
    choice: int
    promo_code: str | None
    first_vote: bool
    answers: list[int]
    completed: bool
    amount_minor: int = 0
    currency: str = ""
    reward_status: RewardDeliveryStatus | None = None


async def vote(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    survey_id: int,
    choice: int,
    step: int = 0,
    *,
    audience_service: AudienceSegmentationService | None = None,
) -> VoteReceipt:
    survey = await session.get(
        Survey, survey_id, with_for_update={"read": True}, populate_existing=True
    )
    if survey is None:
        raise ValueError("survey_unavailable")
    user = await user_dal.lock_user_by_id(session, user_id)
    if user is None or user.is_banned:
        raise ValueError("survey_unavailable")
    row = await session.get(
        SurveyRecipient, (survey_id, user_id), with_for_update=True, populate_existing=True
    )
    matched = (
        await audience_service.matching_content_targets(user_id, set(survey.audience_targets))
        if audience_service is not None
        and survey.audience_targets
        and (row is None or not row.invited)
        else set()
    )
    if not visible_to(survey, row, matched):
        raise ValueError("survey_unavailable")
    if survey.closed:
        raise ValueError("survey_closed")
    answers = previous_answers(row)
    if row is not None and 0 <= step < len(answers):
        completed = row.choice is not None
        grant = (
            await reward_dal.grant_for_event(session, user_id, "survey", str(survey_id))
            if completed
            else None
        )
        return VoteReceipt(
            answers[step],
            row.promo_code,
            False,
            answers,
            completed,
            grant.amount_minor if grant else 0,
            grant.currency if grant else "",
            delivery_status(grant) if grant else None,
        )
    questions = survey_questions(survey)
    if (
        step != len(answers)
        or not 0 <= step < len(questions)
        or not 0 <= choice < len(questions[step]["options"])
    ):
        raise ValueError("survey_unavailable")
    if row is None:
        row = SurveyRecipient(survey_id=survey_id, user_id=user_id, invited=False)
        session.add(row)
    answers.append(choice)
    if len(answers) < len(questions):
        row.answers = answers
        await session.flush()
        return VoteReceipt(choice, None, True, answers, False)
    benefit = survey.benefit
    amount_minor, currency = 0, ""
    reward_status: RewardDeliveryStatus | None = None
    if survey.mode == "instant":
        try:
            grant = await grant_reward(
                session,
                settings,
                user_id=user_id,
                source="survey",
                event_key=str(survey.id),
                expected_currency=benefit.get("currency"),
                reward=Reward(
                    amount_minor=benefit.get("amount_minor", 0),
                    days=benefit["days"],
                    regular_bytes=round(benefit["regular_gb"] * GIB),
                    premium_bytes=round(benefit["premium_gb"] * GIB),
                ),
            )
        except RewardBalanceUnavailable as exc:
            raise ValueError("survey_balance_unavailable") from exc
        amount_minor, currency = grant.amount_minor, grant.currency
        reward_status = delivery_status(grant)
    elif survey.mode == "promo":
        promo = await PromoCodeService.issue_code(
            session,
            effects=PromoEffects(
                bonus_days=benefit["days"],
                regular_traffic_gb=benefit["regular_gb"],
                premium_traffic_gb=benefit["premium_gb"],
            ),
            code=None,
            max_activations=1,
            valid_until=None,
            origin=f"survey_{survey.id}",
            created_by_admin_id=None,
            user_id=user_id,
        )
        row.promo_code = promo.code
        session.add_all(
            SurveyPromoDelivery(promo_code_id=promo.promo_code_id, channel=channel)
            for channel in ("telegram", "email")
        )
    row.answers = answers
    row.choice, row.voted_at = answers[0], datetime.now(UTC)
    await session.flush()
    return VoteReceipt(
        choice, row.promo_code, True, answers, True, amount_minor, currency, reward_status
    )
