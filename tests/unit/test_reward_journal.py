"""Reward journal lines read the same in the bot's log views and the CSV export as on the web."""

import csv
import io
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from bot.handlers.admin import logs_admin
from bot.handlers.admin.user_management_info import handle_view_user_logs
from bot.middlewares.i18n import JsonI18n
from bot.services.reward_journal import NBSP, journal_content_text, reward_journal_text
from bot.services.reward_service import GIB
from db.activity_models import MessageLog
from db.base import Base
from db.dal import message_log_dal
from db.models import User
from db.reward_models import RewardGrant

I18N = JsonI18n("locales", "ru")
FULL_RU = (
    "#1 · За приглашение друга · 3 дня · постоянный трафик 5 ГБ · премиум-трафик 2 ГБ · 150.00 ₽"
)
STORED = "#1 · referral_inviter · 3 days · permanent · 5 GiB regular · 2 GiB premium · 150.00 RUB"
LEGACY = "#999 · survey · 2 days"


def translate(language: str):
    return lambda key, **params: I18N.gettext(language, key, **params)


def grant(**overrides) -> RewardGrant:
    values = {
        "id": 1,
        "source": "referral_inviter",
        "days": 0,
        "regular_bytes": 0,
        "premium_bytes": 0,
        "permanent": False,
        "amount_minor": 0,
        "currency": "",
    }
    values.update(overrides)
    return RewardGrant(**values)


def full_grant() -> RewardGrant:
    return grant(
        days=3,
        regular_bytes=5 * GIB,
        premium_bytes=2 * GIB,
        permanent=True,
        amount_minor=15000,
        currency="RUB",
    )


def plain(text: str) -> str:
    return text.replace(NBSP, " ")


def test_words_a_reward_like_the_web_journal():
    text = reward_journal_text(full_grant(), translate("ru"))
    assert plain(text) == FULL_RU
    # Numbers never wrap away from their units in a Telegram message.
    for unit in ("3 дня", "5 ГБ", "2 ГБ", "150.00 ₽"):
        assert unit.replace(" ", NBSP) in text
    assert plain(reward_journal_text(full_grant(), translate("en"))) == (
        "#1 · Friend invited · 3 days · permanent traffic 5 GB · premium traffic 2 GB · 150.00 ₽"
    )


@pytest.mark.parametrize(
    ("days", "words"),
    [(1, "1 день"), (2, "2 дня"), (5, "5 дней"), (11, "11 дней"), (21, "21 день")],
)
def test_pluralizes_days(days, words):
    assert plain(reward_journal_text(grant(days=days), translate("ru"))).endswith(words)


def test_names_the_traffic_mode_once_and_keeps_unknown_sources():
    ru = translate("ru")
    both = grant(source="survey", regular_bytes=int(3.5 * GIB), premium_bytes=int(1.25 * GIB))
    assert plain(reward_journal_text(both, ru)) == (
        "#1 · За участие в опросе · переносимый трафик 3.5 ГБ · премиум-трафик 1.25 ГБ"
    )
    premium = grant(source="referral_welcome", premium_bytes=1024 * GIB, permanent=True)
    assert plain(reward_journal_text(premium, ru)) == (
        "#1 · Приветственный бонус · постоянный премиум-трафик 1 024 ГБ"
    )
    assert plain(reward_journal_text(grant(source="plugin_bonus", days=1), ru)) == (
        "#1 · plugin_bonus · 1 день"
    )
    assert plain(reward_journal_text(grant(amount_minor=250, currency="USD"), ru)) == (
        "#1 · За приглашение друга · 2.50 USD"
    )


def test_lines_without_a_known_grant_keep_their_stored_text():
    rewards = {1: full_grant()}
    ru = translate("ru")
    lost = SimpleNamespace(event_type="reward.granted", content=LEGACY)
    other = SimpleNamespace(event_type="command:/start", content="#1 · not a reward")
    known = SimpleNamespace(event_type="reward.granted", content=STORED)
    assert journal_content_text(lost, rewards, ru) == LEGACY
    assert journal_content_text(other, rewards, ru) == "#1 · not a reward"
    assert plain(journal_content_text(known, rewards, ru)) == FULL_RU


class BotRewardJournalTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.sessions.begin() as session:
            session.add(User(user_id=2, first_name="Ann"))
            await session.flush()
            reward = full_grant()
            reward.user_id, reward.event_key = 2, "payment:5"
            session.add(reward)
            session.add_all(
                [
                    MessageLog(target_user_id=2, event_type="reward.granted", content=STORED),
                    MessageLog(target_user_id=2, event_type="reward.granted", content=LEGACY),
                ]
            )

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def test_log_pages_word_rewards_in_the_admin_language(self):
        message = SimpleNamespace(edit_text=AsyncMock())
        async with self.sessions() as session:
            logs = await message_log_dal.get_all_message_logs(session, 10, 0)
            await logs_admin._display_formatted_logs(
                target_message=message,
                logs=logs,
                total_logs=len(logs),
                current_page_idx=0,
                settings=SimpleNamespace(LOGS_PAGE_SIZE=10),
                title_key="admin_all_logs_title",
                base_pagination_callback_data="admin_logs:view_all",
                i18n=I18N,
                current_lang="ru",
                session=session,
            )
        text = message.edit_text.await_args.args[0]
        assert f"<i>reward.granted</i>: {FULL_RU}" in plain(text)
        assert f"5{NBSP}ГБ" in text
        assert STORED not in text
        assert f"<i>reward.granted</i>: {LEGACY}" in text
        # Reward lines have no author: they are signed by a word, not a raw locale key.
        assert "<b>Система</b> (ID: N/A)" in text
        assert "system_or_unknown_user" not in text

    async def test_user_card_recent_actions_word_rewards_without_cutting_them(self):
        callback = SimpleNamespace(
            data="ul:2:0", message=SimpleNamespace(edit_text=AsyncMock()), answer=AsyncMock()
        )
        async with self.sessions() as session:
            user = await session.get(User, 2)
            await handle_view_user_logs(
                callback, user, session, SimpleNamespace(), I18N, "en", origin=""
            )
        text = plain(callback.message.edit_text.await_args.args[0])
        assert "#1 · Friend invited · 3 days · permanent traffic 5 GB" in text
        assert "premium traffic 2 GB · 150.00 ₽" in text
        assert LEGACY in text

    async def _add_user_written_log(self) -> None:
        async with self.sessions.begin() as session:
            session.add(MessageLog(target_user_id=2, event_type="command:/x<y", content="a <3"))

    async def test_log_pages_quote_user_written_text(self):
        await self._add_user_written_log()
        message = SimpleNamespace(edit_text=AsyncMock())
        async with self.sessions() as session:
            logs = await message_log_dal.get_all_message_logs(session, 10, 0)
            await logs_admin._display_formatted_logs(
                target_message=message,
                logs=logs,
                total_logs=len(logs),
                current_page_idx=0,
                settings=SimpleNamespace(LOGS_PAGE_SIZE=10),
                title_key="admin_all_logs_title",
                base_pagination_callback_data="admin_logs:view_all",
                i18n=I18N,
                current_lang="ru",
                session=session,
            )
        text = message.edit_text.await_args.args[0]
        assert "a &lt;3" in text
        assert "command:/x&lt;y" in text
        assert "a <3" not in text

    async def test_user_card_recent_actions_quote_user_written_text(self):
        await self._add_user_written_log()
        callback = SimpleNamespace(
            data="ul:2:0", message=SimpleNamespace(edit_text=AsyncMock()), answer=AsyncMock()
        )
        async with self.sessions() as session:
            user = await session.get(User, 2)
            await handle_view_user_logs(
                callback, user, session, SimpleNamespace(), I18N, "en", origin=""
            )
        text = callback.message.edit_text.await_args.args[0]
        assert "a &lt;3" in text
        assert "command:/x&lt;y" in text
        assert "a <3" not in text

    async def test_csv_export_words_rewards_in_the_exporting_admin_language(self):
        callback = SimpleNamespace(
            data="admin_logs:export_csv",
            message=SimpleNamespace(
                edit_text=AsyncMock(), answer=AsyncMock(), answer_document=AsyncMock()
            ),
            answer=AsyncMock(),
        )
        async with self.sessions() as session:
            await logs_admin.export_logs_csv_handler(
                callback,
                SimpleNamespace(DEFAULT_LANGUAGE="ru"),
                {"current_language": "ru", "i18n_instance": I18N},
                session,
            )
        document = callback.message.answer_document.await_args.args[0]
        rows = list(csv.reader(io.StringIO(document.data.decode("utf-8-sig"))))
        content = rows[0].index(I18N.gettext("ru", "admin_csv_header_content"))
        contents = {row[content] for row in rows[1:]}
        # Plain spaces keep the file searchable; a lost grant keeps the stored text.
        assert contents == {FULL_RU, LEGACY}
