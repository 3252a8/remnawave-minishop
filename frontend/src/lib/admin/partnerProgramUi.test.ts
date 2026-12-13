import { describe, expect, it } from "vitest";

import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

import { partnerAdminErrorMessage, shouldShowPartnerReferralImport } from "./partnerProgramUi.js";

describe("partner referral import visibility", () => {
  it("hides the banner after every referral was converted", () => {
    expect(shouldShowPartnerReferralImport(0, 0)).toBe(false);
  });

  it("keeps the banner for actionable imports, conflicts, and preview fixtures", () => {
    expect(shouldShowPartnerReferralImport(1, 0)).toBe(true);
    expect(shouldShowPartnerReferralImport(0, 1)).toBe(true);
    expect(shouldShowPartnerReferralImport(0, 0, true)).toBe(true);
  });
});

describe("partner admin error messages", () => {
  const messages: Record<string, string> = {
    error_partner_not_found: "Partner not found. Refresh the list.",
    partners_action_failed: "Action failed",
    error_partner_reason_required: "Enter the reason.",
  };
  const at = (key: string, _vars: Record<string, unknown> = {}, fallback = "") =>
    messages[key] || fallback || key;
  const rejected = (code: string) =>
    Object.assign(new Error(code), { payload: { ok: false, error: code, message: code } });

  it("translates a known partner code instead of showing it raw", () => {
    expect(partnerAdminErrorMessage(rejected("partner_not_found"), at)).toBe(
      messages.error_partner_not_found
    );
    expect(partnerAdminErrorMessage(rejected("withdrawal_rejection_reason_required"), at)).toBe(
      messages.error_partner_reason_required
    );
  });

  it("falls back to a readable message for unknown codes and network failures", () => {
    expect(partnerAdminErrorMessage(rejected("partner_auto_enrollment_failed"), at)).toBe(
      messages.partners_action_failed
    );
    expect(partnerAdminErrorMessage(new TypeError("Failed to fetch"), at)).toBe(
      messages.partners_action_failed
    );
    expect(partnerAdminErrorMessage(rejected("referral_program_enabled"), at, "Count failed")).toBe(
      "Count failed"
    );
  });

  it("keeps an already translated message", () => {
    expect(partnerAdminErrorMessage(new Error("The rate changed. Reload the page."), at)).toBe(
      "The rate changed. Reload the page."
    );
  });

  it("has both base translations for every mapped partner code", () => {
    const codes = [
      "already_partner",
      "application_user_deleted",
      "insufficient_partner_balance",
      "invalid_commission_rate",
      "invalid_withdrawal_transition",
      "partner_balance_zero_amount",
      "partner_closed",
      "partner_encryption_key_missing",
      "partner_not_found",
      "pause_reason_required",
      "withdrawal_rejection_reason_required",
      "referral_program_enabled",
      "settlement_amount_required",
      "stale_application",
      "stale_withdrawal",
      "withdrawal_requisites_unavailable",
    ];
    for (const [locale, bundle] of Object.entries({ ru, en }) as [
      string,
      Record<string, string>,
    ][]) {
      const translate = (key: string) => bundle[`admin_${key}`] || "";
      for (const code of codes) {
        const message = partnerAdminErrorMessage(rejected(code), translate, "missing");
        expect(message, `${locale}:${code}`).toBeTruthy();
        expect(message, `${locale}:${code}`).not.toBe("missing");
        expect(message, `${locale}:${code}`).not.toBe(code);
      }
    }
  });
});
