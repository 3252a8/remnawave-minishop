import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from bot.infra import events
from bot.services import subscription_notification_worker as worker_module
from bot.services.subscription_lifecycle_notifications import SubscriptionNotificationDelivery
from bot.services.subscription_notification_worker import SubscriptionNotificationWorker
from db.dal import subscription_dal


def _worker(**overrides):
    settings_payload = {
        "SUBSCRIPTION_NOTIFY_DAYS_BEFORE": 3,
        "SUBSCRIPTION_NOTIFY_HOURS_BEFORE": 3,
        "SUBSCRIPTION_NOTIFY_ON_EXPIRE": True,
        "SUBSCRIPTION_NOTIFY_AFTER_EXPIRE": True,
        "SUBSCRIPTION_NOTIFICATION_WORKER_TICK_SECONDS": 300,
        **overrides,
    }
    settings = SimpleNamespace(**settings_payload)
    return SubscriptionNotificationWorker(
        settings=settings,
        session_factory=object(),
        bot=object(),
        i18n=object(),
        panel_service=object(),
        subscription_service=object(),
    )


def _sub(
    end_date,
    *,
    suppress_early_expiry_notifications=False,
    user_id=123,
    subscription_id=1,
    start_date=None,
    duration_months=None,
    provider=None,
    status_from_panel=None,
    tariff_key=None,
):
    return SimpleNamespace(
        end_date=end_date,
        suppress_early_expiry_notifications=suppress_early_expiry_notifications,
        user_id=user_id,
        subscription_id=subscription_id,
        start_date=start_date,
        duration_months=duration_months,
        provider=provider,
        status_from_panel=status_from_panel,
        tariff_key=tariff_key,
    )


def test_stage_prefers_hour_reminder_over_day_backlog():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    stage = _worker().stage_for_subscription(_sub(now + timedelta(hours=2, minutes=30)), now)

    assert stage.key == "before_3h"
    assert stage.message_key == "subscription_hours_notification"
    assert stage.hours_before == 3


def test_stage_uses_most_imminent_day_reminder():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    stage = _worker().stage_for_subscription(_sub(now + timedelta(hours=23)), now)

    assert stage.key == "before_1d"
    assert stage.message_key == "subscription_24h_notification"


def test_stage_sends_expired_during_first_day_after_end():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    stage = _worker().stage_for_subscription(_sub(now - timedelta(hours=1)), now)

    assert stage.key == "expired"
    assert stage.message_key == "subscription_expired_notification"


def test_stage_sends_yesterday_notice_only_after_first_day():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    stage = _worker().stage_for_subscription(_sub(now - timedelta(hours=25)), now)

    assert stage.key == "expired_24h_after"
    assert stage.message_key == "subscription_expired_yesterday_notification"


def test_promo_subscription_skips_day_before_reminders():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(
        now + timedelta(hours=23),
        suppress_early_expiry_notifications=True,
        start_date=now - timedelta(days=2),
        status_from_panel="ACTIVE_BONUS",
    )

    assert _worker().stage_for_subscription(sub, now) is None


def test_extended_suppressed_subscription_gets_day_before_reminder():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(
        now + timedelta(days=2, hours=23),
        suppress_early_expiry_notifications=True,
        start_date=now - timedelta(days=27),
        duration_months=0,
        status_from_panel="ACTIVE_EXTENDED_BY_BOT",
    )
    stage = _worker().stage_for_subscription(sub, now)

    assert stage.key == "before_3d"
    assert stage.message_key == "subscription_72h_notification"


def test_paid_subscription_with_stale_suppression_gets_day_before_reminder():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(
        now + timedelta(hours=23),
        suppress_early_expiry_notifications=True,
        duration_months=1,
    )
    stage = _worker().stage_for_subscription(sub, now)

    assert stage.key == "before_1d"
    assert stage.message_key == "subscription_24h_notification"


def test_promo_subscription_still_gets_hours_before_reminder():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now + timedelta(hours=2, minutes=30), suppress_early_expiry_notifications=True)
    stage = _worker().stage_for_subscription(sub, now)

    assert stage.key == "before_3h"
    assert stage.hours_before == 3


def test_promo_subscription_still_gets_expiry_notice():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now - timedelta(hours=1), suppress_early_expiry_notifications=True)
    stage = _worker().stage_for_subscription(sub, now)

    assert stage.key == "expired"
    assert stage.message_key == "subscription_expired_notification"


def test_expired_row_superseded_when_user_has_newer_active_subscription():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now - timedelta(hours=25), user_id=555, subscription_id=244)
    # The user renewed into another active row that runs well into the future.
    latest_active = {555: now + timedelta(days=29)}

    assert _worker()._superseded_by_active_subscription(sub, latest_active, now) is True


def test_single_live_row_is_not_treated_as_superseded():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now + timedelta(hours=23), user_id=555, subscription_id=244)
    # The only active coverage is this very row, so the "ending soon" reminder
    # must still go out.
    latest_active = {555: sub.end_date}

    assert _worker()._superseded_by_active_subscription(sub, latest_active, now) is False


def test_expired_row_without_other_coverage_is_not_superseded():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now - timedelta(hours=25), user_id=555, subscription_id=244)

    assert _worker()._superseded_by_active_subscription(sub, {}, now) is False


def test_expired_event_stage_ignores_delivery_flags():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    worker = _worker(
        SUBSCRIPTION_NOTIFY_ON_EXPIRE=False,
        SUBSCRIPTION_NOTIFY_AFTER_EXPIRE=False,
    )

    assert worker.stage_for_subscription(_sub(now - timedelta(hours=1)), now) is None
    expired_stage = worker.stage_for_subscription(
        _sub(now - timedelta(hours=1)),
        now,
        respect_delivery_flags=False,
    )
    lapsed_stage = worker.stage_for_subscription(
        _sub(now - timedelta(hours=25)),
        now,
        respect_delivery_flags=False,
    )
    assert expired_stage is not None
    assert lapsed_stage is not None
    assert expired_stage.key == "expired"
    assert lapsed_stage.key == "expired_24h_after"


def test_expiry_event_is_recorded_with_event_channel(monkeypatch):
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    worker = _worker()
    sub = _sub(now - timedelta(hours=1), user_id=55, subscription_id=44, tariff_key="pro")
    stage = worker.stage_for_subscription(sub, now, respect_delivery_flags=False)
    assert stage is not None
    recorded = []
    emitted = []

    async def fake_has_notification(session, subscription_id, notification_key):
        return False

    async def fake_record_notification(session, subscription_id, notification_key, *, sent_at):
        recorded.append((subscription_id, notification_key, sent_at))

    async def fake_emit_model(payload):
        emitted.append(payload)

    monkeypatch.setattr(
        subscription_dal,
        "has_subscription_notification",
        fake_has_notification,
    )
    monkeypatch.setattr(
        subscription_dal,
        "record_subscription_notification",
        fake_record_notification,
    )
    monkeypatch.setattr(events, "emit_model", fake_emit_model)

    asyncio.run(worker._emit_expiry_event_once(object(), sub, stage, now))

    assert recorded == [(44, "expired:event", now)]
    assert len(emitted) == 1
    assert emitted[0].EVENT_NAME == events.SUBSCRIPTION_EXPIRED
    assert emitted[0].user_id == 55
    assert emitted[0].subscription_id == 44
    assert emitted[0].tariff_key == "pro"


_RECURRING_ON = SimpleNamespace(recurring_active=True)


def _renewing_worker(recurring_service=_RECURRING_ON):
    worker = _worker(DEFAULT_LANGUAGE="en")
    worker.subscription_service = SimpleNamespace(
        recurring_service_for=lambda provider: recurring_service
    )
    worker.i18n = SimpleNamespace(gettext=lambda lang, key, **kwargs: key)
    return worker


def test_auto_renew_subscription_gets_the_webhook_48h_notice_not_a_second_one():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    worker = _renewing_worker()
    sub = _sub(now + timedelta(hours=40), provider="yookassa", tariff_key="pro")
    sub.auto_renew_enabled = True
    sub.user = SimpleNamespace(language_code="ru")
    stage = worker.stage_for_subscription(sub, now)
    assert stage is not None and stage.key == "before_2d"

    delivered, markup = worker._delivery_for(sub, stage)

    # The panel webhook sends this same key, so one of the two paths finds it already sent.
    assert delivered.key == "before_2d_autorenew"
    assert delivered.message_key == "autorenew_48h_charge_tomorrow_notice"
    assert markup is not None
    assert markup.inline_keyboard[0][0].callback_data == "autorenew:cancel"


def test_48h_notice_stays_plain_without_a_working_auto_renew():
    now = datetime(2026, 5, 28, 12, tzinfo=UTC)
    sub = _sub(now + timedelta(hours=40), provider="yookassa", tariff_key="pro")
    sub.user = None
    stage = _worker().stage_for_subscription(sub, now)
    assert stage is not None

    sub.auto_renew_enabled = False
    assert _renewing_worker()._delivery_for(sub, stage) == (stage, None)
    sub.auto_renew_enabled = True
    assert _renewing_worker(recurring_service=None)._delivery_for(sub, stage) == (stage, None)
    one_day = _worker().stage_for_subscription(
        _sub(now + timedelta(hours=10), provider="yookassa"), now
    )
    assert one_day is not None and one_day.key == "before_1d"
    assert _renewing_worker()._delivery_for(sub, one_day) == (one_day, None)


class _PassSession:
    """A worker session that logs commits and returns ``rows`` for the pass query."""

    def __init__(self, rows, log):
        self.rows = rows
        self.log = log
        self.statements = []

    async def execute(self, statement, params=None):
        if params is not None:
            self.log.append("lock")
            return None
        self.statements.append(statement)
        rows = list(self.rows)
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))

    async def commit(self):
        self.log.append("commit")


def test_expiry_tick_commits_each_sent_stage_before_the_next(monkeypatch):
    now = datetime.now(UTC)
    worker = _worker()
    subs = [
        _sub(now + timedelta(hours=2), subscription_id=1),
        _sub(now + timedelta(hours=2), subscription_id=2),
        _sub(now + timedelta(hours=2), subscription_id=3),
    ]
    log = []

    async def no_newer_coverage(session, user_ids, *, now):
        return {}

    async def send_stage(session, sub, stage, **kwargs):
        log.append(("send", sub.subscription_id))
        if sub.subscription_id == 3:
            raise RuntimeError("worker stopped mid-pass")
        return SubscriptionNotificationDelivery(telegram_sent=sub.subscription_id == 1)

    monkeypatch.setattr(subscription_dal, "get_latest_active_end_dates", no_newer_coverage)
    worker.lifecycle_notifications.send_stage = send_stage

    with pytest.raises(RuntimeError):
        asyncio.run(worker.expiry_tick(_PassSession(subs, log)))

    # The first message's mark is already committed when the pass dies on the third one.
    assert log == [("send", 1), "commit", "lock", ("send", 2), ("send", 3)]


def test_trial_traffic_tick_commits_each_depleted_notice(monkeypatch):
    worker = _worker()
    now = datetime.now(UTC)
    subs = [
        SimpleNamespace(
            subscription_id=subscription_id,
            user_id=subscription_id,
            panel_user_uuid="",
            traffic_used_bytes=100,
            traffic_limit_bytes=100,
            end_date=now + timedelta(days=1),
        )
        for subscription_id in (1, 2)
    ]
    log = []

    async def no_panel_users(*args, **kwargs):
        return SimpleNamespace(users_by_reference={})

    async def not_sent(session, subscription_id, notification_key):
        return False

    async def record(session, subscription_id, notification_key, *, sent_at):
        log.append(("mark", subscription_id, notification_key))

    async def send_depleted(session, sub, **kwargs):
        if sub.subscription_id == 2:
            raise RuntimeError("worker stopped mid-pass")
        return {"telegram": True, "email": False}

    monkeypatch.setattr(worker_module, "load_panel_users_by_reference", no_panel_users)
    monkeypatch.setattr(subscription_dal, "has_subscription_notification", not_sent)
    monkeypatch.setattr(subscription_dal, "record_subscription_notification", record)
    worker._send_trial_traffic_depleted = send_depleted

    with pytest.raises(RuntimeError):
        asyncio.run(worker.trial_traffic_tick(_PassSession(subs, log)))

    assert log == [("mark", 1, "trial_traffic_depleted:telegram"), "commit", "lock"]


def test_trial_traffic_check_leaves_tariff_subscriptions_to_the_tariff_worker(monkeypatch):
    # A bonus with a tariff matches the trial check (duration_months == 0), while
    # the tariff worker already warns every subscription with a tariff.
    worker = _worker()
    session = _PassSession([], [])

    async def no_panel_users(*args, **kwargs):
        return SimpleNamespace(users_by_reference={})

    monkeypatch.setattr(worker_module, "load_panel_users_by_reference", no_panel_users)

    asyncio.run(worker.trial_traffic_tick(session))

    (statement,) = session.statements
    criteria = {
        str(clause.compile(dialect=postgresql.dialect()))
        for clause in statement.whereclause.clauses
    }
    assert "subscriptions.tariff_key IS NULL" in criteria
