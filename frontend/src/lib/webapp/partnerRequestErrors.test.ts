import { describe, expect, it } from "vitest";
import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

import {
  partnerApplicationAlreadySent,
  partnerApplicationErrorMessage,
  partnerErrorCode,
  partnerWithdrawalErrorMessage,
} from "./partnerRequestErrors.js";
import type { Translate } from "./types.js";

const t: Translate = (key, params = {}) =>
  Object.keys(params).length ? `${key}:${JSON.stringify(params)}` : key;
const limits = { minimum: "500 ₽", maximum: "5 000 ₽", available: "7 200 ₽" };

function serviceError(payload: Record<string, unknown>, status = 429): Error {
  return Object.assign(new Error("service_unavailable"), { status, payload });
}

describe("partner request errors", () => {
  it("reads the code from a rejected envelope and from a thrown 5xx/429 error", () => {
    expect(partnerErrorCode({ ok: false, error: "withdrawal_above_maximum" })).toBe(
      "withdrawal_above_maximum"
    );
    expect(
      partnerErrorCode(serviceError({ ok: false, error: "too_many_active_withdrawals" }))
    ).toBe("too_many_active_withdrawals");
    expect(partnerErrorCode(new TypeError("Failed to fetch"))).toBe("");
    expect(partnerErrorCode(null)).toBe("");
  });

  it("explains a rejected withdrawal with the limit that was broken", () => {
    expect(
      partnerWithdrawalErrorMessage({ ok: false, error: "withdrawal_above_maximum" }, t, limits)
    ).toBe('wa_partner_withdrawal_amount_above_maximum:{"maximum":"5 000 ₽"}');
    expect(
      partnerWithdrawalErrorMessage({ ok: false, error: "withdrawal_below_minimum" }, t, limits)
    ).toBe('wa_partner_withdrawal_amount_error:{"minimum":"500 ₽"}');
    expect(
      partnerWithdrawalErrorMessage({ ok: false, error: "insufficient_partner_balance" }, t, limits)
    ).toBe('wa_partner_withdrawal_amount_over:{"available":"7 200 ₽"}');
    expect(
      partnerWithdrawalErrorMessage(serviceError({ error: "withdrawal_rate_limited" }), t, limits)
    ).toBe("wa_partner_request_rate_limited");
  });

  it("never shows a raw code or transport text for a withdrawal", () => {
    expect(partnerWithdrawalErrorMessage(new TypeError("Failed to fetch"), t, limits)).toBe(
      "wa_partner_withdrawal_create_error"
    );
    expect(
      partnerWithdrawalErrorMessage({ ok: false, error: "partner_not_active" }, t, limits)
    ).toBe("wa_partner_withdrawal_create_error");
    expect(
      partnerWithdrawalErrorMessage({ ok: false, error: "withdrawal_above_maximum" }, t, {
        ...limits,
        maximum: "",
      })
    ).toBe("wa_partner_withdrawal_create_error");
  });

  it("reloads instead of failing when the application already exists", () => {
    expect(partnerApplicationAlreadySent({ ok: false, error: "application_already_pending" })).toBe(
      true
    );
    expect(partnerApplicationAlreadySent({ ok: false, error: "already_partner" })).toBe(true);
    expect(partnerApplicationAlreadySent({ ok: false, error: "reapplication_not_allowed" })).toBe(
      false
    );
    expect(
      partnerApplicationErrorMessage(serviceError({ error: "application_rate_limited" }), t)
    ).toBe("wa_partner_request_rate_limited");
    expect(partnerApplicationErrorMessage(new TypeError("Load failed"), t)).toBe(
      "wa_partner_application_send_error"
    );
  });

  it("has every message in both base locales", () => {
    for (const key of [
      "wa_partner_withdrawal_amount_above_maximum",
      "wa_partner_withdrawal_too_many_active",
      "wa_partner_request_rate_limited",
    ]) {
      expect((ru as Record<string, string>)[key], key).toBeTruthy();
      expect((en as Record<string, string>)[key], key).toBeTruthy();
    }
  });
});
