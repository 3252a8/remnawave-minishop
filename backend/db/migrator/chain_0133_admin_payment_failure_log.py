"""Retain provider failures independently of the customer notification lifecycle."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .engine import Migration


def _upgrade(connection: Connection) -> None:
    connection.execute(
        text("""
        CREATE TABLE IF NOT EXISTS admin_payment_failure_windows (
            provider TEXT NOT NULL, window_start TIMESTAMPTZ NOT NULL,
            failures INTEGER NOT NULL, payment_id INTEGER NOT NULL, reason TEXT NOT NULL,
            PRIMARY KEY (window_start, provider)
        )
    """)
    )
    connection.execute(
        text("""
        CREATE OR REPLACE FUNCTION capture_admin_payment_failure() RETURNS trigger AS $$
        DECLARE bucket TIMESTAMPTZ;
        BEGIN
            IF NEW.status NOT IN ('failed', 'failed_creation')
               OR (TG_OP = 'UPDATE' AND OLD.status IN ('failed', 'failed_creation'))
               OR lower(coalesce(NEW.provider_cancellation_party, '')) IN ('user', 'customer')
               OR lower(coalesce(NEW.failure_kind, '')) IN
                   ('checkout_expired', 'superseded_checkout', 'consent_or_method_changed',
                    'provider_subscription_cancelled')
               OR lower(coalesce(NEW.provider_cancellation_reason, '')) IN
                   ('expired_on_confirmation', 'expired_on_capture', 'canceled_by_user')
               OR lower(coalesce(NEW.failure_provider_code, '')) IN
                   ('expired', 'new', 'check', 'pending', 'active', 'cancel', 'canceled',
                    'cancelled', 'invoice_cancelled', 'invoice_expired', 'payment_cancelled',
                    'refunded', 'chargeback', 'voided', 'created', 'checkout.session.expired')
            THEN RETURN NEW; END IF;
            bucket := date_trunc('hour', statement_timestamp())
                + floor(extract(minute FROM statement_timestamp()) / 10) * INTERVAL '10 minutes';
            INSERT INTO admin_payment_failure_windows
                (provider, window_start, failures, payment_id, reason)
            VALUES (NEW.provider, bucket, 1, NEW.payment_id,
                coalesce(nullif(NEW.failure_provider_code, ''), NEW.failure_http_status::text,
                         NEW.failure_kind, NEW.status))
            ON CONFLICT (window_start, provider) DO UPDATE SET
                failures = admin_payment_failure_windows.failures + 1,
                payment_id = excluded.payment_id, reason = excluded.reason;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    )
    connection.execute(
        text("""
        CREATE TRIGGER admin_payment_failed AFTER INSERT OR UPDATE OF status ON payments
        FOR EACH ROW WHEN (NEW.status IN ('failed','failed_creation'))
        EXECUTE FUNCTION capture_admin_payment_failure()
    """)
    )


CHAIN_0133_ADMIN_PAYMENT_FAILURE_LOG = [
    Migration("0133_admin_payment_failure_log", "Queue provider failure summaries", _upgrade)
]
