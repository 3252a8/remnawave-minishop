from unittest.mock import MagicMock

from db.migrator.chain_0152_payment_lknpd_receipt import CHAIN_0152_PAYMENT_LKNPD_RECEIPT
from db.models import Payment


def test_payment_model_keeps_lknpd_receipt_columns_nullable() -> None:
    for name in ("lknpd_receipt_status", "lknpd_receipt_uuid", "lknpd_receipt_at"):
        assert Payment.__table__.columns[name].nullable is True


def test_migration_adds_lknpd_receipt_columns_idempotently() -> None:
    connection = MagicMock()

    CHAIN_0152_PAYMENT_LKNPD_RECEIPT[0].upgrade(connection)

    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    assert statements == [
        "ALTER TABLE payments ADD COLUMN IF NOT EXISTS lknpd_receipt_status VARCHAR(16)",
        "ALTER TABLE payments ADD COLUMN IF NOT EXISTS lknpd_receipt_uuid VARCHAR(64)",
        "ALTER TABLE payments ADD COLUMN IF NOT EXISTS lknpd_receipt_at TIMESTAMPTZ",
    ]
