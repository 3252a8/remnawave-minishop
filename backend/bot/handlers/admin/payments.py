import html
import io
import logging
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import F, Router, types
from aiogram.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline.admin_keyboards import get_back_to_stats_monitoring_keyboard
from bot.middlewares.i18n import JsonI18n
from bot.payment_providers import pending_statuses, provider_label_map
from bot.utils.callback_answer import callback_data, callback_message
from bot.utils.csv_export import SpreadsheetWriter
from config.settings import Settings
from config.subscription_periods import payment_uses_fixed_days
from db.dal import payment_dal
from db.models import Payment
from db.payment_identity import payment_transaction_id

logger = logging.getLogger(__name__)

router = Router(name="admin_payments_router")


async def get_payments_with_pagination(
    session: AsyncSession, page: int = 0, page_size: int = 10
) -> tuple[list[Payment], int]:
    """Get payments with pagination and total count."""
    offset = page * page_size

    # Get total count
    total_count = await payment_dal.get_payments_count(session)

    # Get payments for current page
    payments = await payment_dal.get_recent_payment_logs_with_user(
        session, limit=page_size, offset=offset
    )

    return payments, total_count


def format_payment_text(payment: Payment, i18n: JsonI18n, lang: str, settings: Settings) -> str:
    """Format single payment info as text."""
    _ = lambda key, **kwargs: i18n.gettext(lang, key, **kwargs)

    status_emoji = (
        "✅"
        if payment.status == "succeeded"
        else ("⏳" if payment.status in pending_statuses() else "❌")
    )

    user_info = f"User {payment.user_id}"
    if payment.user and payment.user.username:
        user_info += f" (@{payment.user.username})"
    elif payment.user and payment.user.first_name:
        user_info += f" ({html.escape(payment.user.first_name)})"

    payment_date = payment.created_at.strftime("%Y-%m-%d %H:%M") if payment.created_at else "N/A"

    provider_text = provider_label_map(settings, lang).get(
        payment.provider,
        payment.provider or "Unknown",
    )

    sale_base = (payment.sale_mode or "").split("@", 1)[0].split("|", 1)[0]
    traffic_like = sale_base in {"traffic", "traffic_package", "topup", "premium_topup"}
    if traffic_like:
        traffic_val = payment.purchased_gb or payment.subscription_duration_months or 0
        traffic_display = (
            str(int(traffic_val)) if float(traffic_val).is_integer() else f"{traffic_val:g}"
        )
        period_line = _("admin_payment_traffic_label", traffic_gb=traffic_display)
    elif payment_uses_fixed_days(payment) and payment.subscription_duration_days:
        period_line = _("admin_payment_days_label", days=payment.subscription_duration_days)
    else:
        period_line = _(
            "admin_payment_months_label", months=payment.subscription_duration_months or 0
        )
    tariff_line = f"\nTariff: {payment.tariff_key}" if payment.tariff_key else ""
    sale_line = f"\nSale mode: {payment.sale_mode}" if payment.sale_mode else ""
    tx_id = payment_transaction_id(payment)
    tx_line = f"\n🧾 <code>{html.escape(tx_id)}</code>" if tx_id else ""

    return (
        f"{status_emoji} <b>{payment.amount} {payment.currency}</b>{tx_line}\n"
        f"👤 {user_info}\n"
        f"💳 {provider_text}\n"
        f"📅 {payment_date}\n"
        f"{period_line}{tariff_line}{sale_line}\n"
        f"📋 {payment.status}\n"
        f"📝 {payment.description or 'N/A'}"
    )


async def view_payments_handler(
    callback: types.CallbackQuery,
    i18n_data: dict,
    settings: Settings,
    session: AsyncSession,
    page: int = 0,
) -> None:
    """Display paginated list of all payments."""
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    if not i18n or not callback.message:
        await callback.answer("Error processing request.", show_alert=True)
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    page_size = 5  # Show 5 payments per page
    payments, total_count = await get_payments_with_pagination(session, page, page_size)
    total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 1

    if not payments and page == 0:
        await callback_message(callback).edit_text(
            _("admin_no_payments_found"),
            reply_markup=get_back_to_stats_monitoring_keyboard(current_lang, i18n),
            parse_mode="HTML",
        )
        await callback.answer()
        return

    # Format payments text
    text_parts = [_("admin_payments_header")]
    text_parts.append(
        _(
            "admin_payments_pagination_info",
            shown=len(payments),
            total=total_count,
            current_page=page + 1,
            total_pages=total_pages,
        )
        + "\n"
    )

    for i, payment in enumerate(payments, 1):
        text_parts.append(
            f"<b>{page * page_size + i}.</b> {format_payment_text(payment, i18n, current_lang, settings)}"  # noqa: E501
        )
        text_parts.append("")  # Empty line between payments

    # Build keyboard with pagination and export
    builder = InlineKeyboardBuilder()

    # Pagination buttons
    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton(text="⬅️", callback_data=f"payments_page:{page - 1}")
        )

    nav_buttons.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop"))

    if page < total_pages - 1:
        nav_buttons.append(
            InlineKeyboardButton(text="➡️", callback_data=f"payments_page:{page + 1}")
        )

    if nav_buttons:
        builder.row(*nav_buttons)

    # Export and refresh buttons
    builder.row(
        InlineKeyboardButton(
            text=_("admin_export_payments_csv"), callback_data="payments_export_csv"
        ),
        InlineKeyboardButton(
            text=_("admin_refresh_payments"), callback_data=f"payments_page:{page}"
        ),
    )

    # Back button
    builder.row(
        InlineKeyboardButton(
            text=_("back_to_stats_monitoring_button"),
            callback_data="admin_section:stats_monitoring",
        )
    )

    await callback_message(callback).edit_text(
        "\n".join(text_parts), reply_markup=builder.as_markup(), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("payments_page:"))
async def payments_pagination_handler(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    """Handle pagination for payments list."""
    try:
        page = int(callback_data(callback).split(":")[1])
        await view_payments_handler(callback, i18n_data, settings, session, page)
    except (ValueError, IndexError):
        await callback.answer("Error processing pagination.", show_alert=True)


@router.callback_query(F.data == "payments_export_csv")
async def export_payments_csv_handler(
    callback: types.CallbackQuery, i18n_data: dict, settings: Settings, session: AsyncSession
) -> None:
    """Export all successful payments to CSV file."""
    current_lang = i18n_data.get("current_language", settings.DEFAULT_LANGUAGE)
    i18n: JsonI18n | None = i18n_data.get("i18n_instance")
    if not i18n:
        await callback.answer("Language service error.", show_alert=True)
        return
    _ = lambda key, **kwargs: i18n.gettext(current_lang, key, **kwargs)

    try:
        # Encode a single CSV record at a time.
        output = io.StringIO()
        writer = SpreadsheetWriter(output)

        # Write header
        writer.writerow(
            [
                _("admin_csv_payment_id"),
                _("admin_csv_user_id"),
                _("admin_csv_username"),
                _("admin_csv_first_name"),
                _("admin_csv_amount"),
                _("admin_csv_currency"),
                _("admin_csv_provider"),
                _("admin_csv_status"),
                _("admin_csv_description"),
                _("admin_csv_units"),
                "sale_mode",
                "tariff_key",
                "purchased_gb",
                _("admin_csv_created_at"),
                _("admin_csv_provider_payment_id"),
                _("admin_csv_transaction_id"),
            ]
        )

        header = output.getvalue().encode("utf-8-sig")
        current_time = datetime.now(UTC).strftime("%Y-%m-%d_%H-%M")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "payments.csv"

            async def send_part(number: int, count: int) -> None:
                file = types.FSInputFile(
                    path, filename=f"payments_export_{current_time}_{number}.csv"
                )
                await callback_message(callback).reply_document(
                    document=file, caption=_("admin_payments_export_success", count=count)
                )

            before = None
            part = 1
            count = 0
            size = len(header)
            path.write_bytes(header)
            while True:
                page = await payment_dal.succeeded_payment_export_page(session, before)
                await session.commit()
                if not page:
                    break
                before = (page[-1].created_at, page[-1].payment_id)
                with path.open("ab") as stream:
                    for payment in page:
                        output.seek(0)
                        output.truncate()
                        units_val = (
                            payment.purchased_gb or payment.subscription_duration_months or ""
                        )
                        if (payment.purchased_gb is not None) and units_val not in ("", None):
                            try:
                                units_val = (
                                    str(int(units_val))
                                    if float(units_val).is_integer()
                                    else f"{units_val:g}"
                                )
                            except Exception:
                                units_val = (
                                    payment.purchased_gb
                                    or payment.subscription_duration_months
                                    or ""
                                )
                        writer.writerow(
                            [
                                payment.payment_id,
                                payment.user_id,
                                payment.username or "",
                                payment.first_name or "",
                                payment.amount,
                                payment.currency,
                                payment.provider or "",
                                payment.status,
                                payment.description or "",
                                units_val,
                                payment.sale_mode or "",
                                payment.tariff_key or "",
                                payment.purchased_gb or "",
                                payment.created_at.strftime("%Y-%m-%d %H:%M:%S")
                                if payment.created_at
                                else "",
                                payment.provider_payment_id or "",
                                payment_transaction_id(payment, minishop_id=payment.minishop_id)
                                or "",
                            ]
                        )
                        record = output.getvalue().encode("utf-8")
                        if size + len(record) > 48 * 1024 * 1024:
                            stream.flush()
                            if count == 0 or len(header) + len(record) > 48 * 1024 * 1024:
                                raise ValueError("Payment row exceeds Telegram upload limit")
                            await send_part(part, count)
                            part += 1
                            stream.seek(0)
                            stream.truncate()
                            stream.write(header)
                            size = len(header)
                            count = 0
                        stream.write(record)
                        size += len(record)
                        count += 1
            if count == 0:
                await callback.answer(_("admin_no_payments_to_export"), show_alert=True)
                return
            await send_part(part, count)

        await callback.answer(_("admin_export_sent"), show_alert=False)

    except Exception as e:
        logger.exception("Failed to export payments CSV: %s", e)
        await callback.answer(_("admin_payments_export_error", error=str(e)), show_alert=True)


@router.callback_query(F.data == "noop")
async def noop_handler(callback: types.CallbackQuery) -> None:
    """Handle no-op callback (for pagination display)."""
    await callback.answer()
