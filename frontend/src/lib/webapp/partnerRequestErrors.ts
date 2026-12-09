import type { Translate } from "./types.js";

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

/**
 * The server's code for a failed partner request. `unwrap` throws the 4xx envelope
 * itself, while the API client throws 5xx and 429 replies as an Error that keeps the
 * envelope in `payload`. A network failure carries no code.
 */
export function partnerErrorCode(error: unknown): string {
  const failure = record(error);
  const payload = record(failure?.payload) || failure;
  return typeof payload?.error === "string" ? payload.error : "";
}

export type PartnerWithdrawalLimits = {
  minimum: string;
  maximum: string;
  available: string;
};

export function partnerWithdrawalErrorMessage(
  error: unknown,
  t: Translate,
  limits: PartnerWithdrawalLimits
): string {
  switch (partnerErrorCode(error)) {
    case "withdrawal_below_minimum":
      return t("wa_partner_withdrawal_amount_error", { minimum: limits.minimum });
    case "withdrawal_above_maximum":
      return limits.maximum
        ? t("wa_partner_withdrawal_amount_above_maximum", { maximum: limits.maximum })
        : t("wa_partner_withdrawal_create_error");
    case "insufficient_partner_balance":
      return t("wa_partner_withdrawal_amount_over", { available: limits.available });
    case "invalid_card_number":
      return t("wa_partner_card_number_invalid");
    case "invalid_phone":
      return t("wa_partner_sbp_phone_invalid");
    case "invalid_crypto_address":
      return t("wa_partner_crypto_address_invalid");
    case "too_many_active_withdrawals":
      return t("wa_partner_withdrawal_too_many_active");
    case "withdrawal_rate_limited":
      return t("wa_partner_request_rate_limited");
    default:
      return t("wa_partner_withdrawal_create_error");
  }
}

/** The application already exists on the server, so reloading shows its real state. */
export function partnerApplicationAlreadySent(error: unknown): boolean {
  const code = partnerErrorCode(error);
  return code === "application_already_pending" || code === "already_partner";
}

export function partnerApplicationErrorMessage(error: unknown, t: Translate): string {
  return partnerErrorCode(error) === "application_rate_limited"
    ? t("wa_partner_request_rate_limited")
    : t("wa_partner_application_send_error");
}
