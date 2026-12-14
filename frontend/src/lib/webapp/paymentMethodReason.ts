/** Why a payment method cannot be picked; every view of the methods says the same. */
import { formatMoney } from "./formatters.js";
import {
  paymentMethodMinimum,
  TELEGRAM_STARS_MINI_APP_REQUIRED,
  type PaymentMethod,
} from "./tariffs.js";
import type { Translate } from "./types.js";

export function paymentMethodDisabledReason(
  method: PaymentMethod | null | undefined,
  t: Translate
): string {
  if (!method?.disabled) return "";
  if (typeof method.disabled_message === "string" && method.disabled_message)
    return method.disabled_message;
  if (method.disabled_reason === TELEGRAM_STARS_MINI_APP_REQUIRED) {
    return t(
      "wa_payment_stars_telegram_required",
      {},
      "Open Minishop from the bot in Telegram to pay with Stars"
    );
  }
  const minimum = paymentMethodMinimum(method);
  if (!minimum) return "";
  const amount = minimum.text || formatMoney(minimum.amount, minimum.currency);
  return t("wa_payment_method_minimum", { amount }, `Minimum payment amount: ${amount}`);
}
