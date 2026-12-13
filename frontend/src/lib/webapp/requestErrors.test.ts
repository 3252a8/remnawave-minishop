import { describe, expect, it } from "vitest";

import { failedRequestCode, isNetworkFailure, requestErrorMessage } from "./requestErrors";

const t = (key: string) => `translated:${key}`;

function serverFailure(status: number, payload: unknown): Error {
  return Object.assign(new Error("service_unavailable"), { status, payload });
}

describe("requestErrorMessage", () => {
  it("translates an unknown code instead of showing the English server phrase", () => {
    const reply = { ok: false, error: "change_failed", message: "Tariff change failed" };
    expect(requestErrorMessage(reply, t, { fallbackKey: "wa_tariff_change_failed" })).toBe(
      "translated:wa_tariff_change_failed"
    );
  });

  it("never shows the client's own error text for a server failure", () => {
    for (const failure of [serverFailure(502, {}), serverFailure(500, { ok: false })]) {
      expect(requestErrorMessage(failure, t, { fallbackKey: "wa_devices_load_failed" })).toBe(
        "translated:wa_devices_load_failed"
      );
    }
  });

  it("keeps the server text of a code the server translated, also inside a 5xx", () => {
    const texts = { fallbackKey: "wa_trial_activation_failed", translatedCodes: ["trial_x"] };
    const reply = { ok: false, error: "trial_x", message: "Server text in Russian" };
    expect(requestErrorMessage(reply, t, texts)).toBe("Server text in Russian");
    expect(requestErrorMessage(serverFailure(502, reply), t, texts)).toBe("Server text in Russian");
    // A server without the translation repeats the code: that is not text for the reader.
    expect(requestErrorMessage({ error: "trial_x", message: "trial_x" }, t, texts)).toBe(
      "translated:wa_trial_activation_failed"
    );
  });

  it("uses the cabinet's own text for a code it knows", () => {
    const texts = {
      fallbackKey: "wa_subscription_reissue_failed",
      codeKeys: { subscription_not_active: "wa_subscription_reissue_requires_subscription" },
    };
    expect(
      requestErrorMessage({ error: "subscription_not_active", message: "Not active" }, t, texts)
    ).toBe("translated:wa_subscription_reissue_requires_subscription");
  });

  it("shows one translated text when the server could not be reached", () => {
    const timeout = Object.assign(new Error("api_request_timeout"), { name: "TimeoutError" });
    for (const failure of [
      new TypeError("Failed to fetch"),
      new TypeError("NetworkError when attempting to fetch resource."),
      new TypeError("Load failed"),
      timeout,
    ]) {
      expect(requestErrorMessage(failure, t, { fallbackKey: "wa_tariff_options_failed" })).toBe(
        "translated:wa_network_error"
      );
    }
  });
});

describe("request failure details", () => {
  it("reads the code from a rejected reply and from inside a 5xx or 429 error", () => {
    expect(failedRequestCode({ ok: false, error: "subscription_not_active" })).toBe(
      "subscription_not_active"
    );
    expect(failedRequestCode(serverFailure(502, { error: "devices_load_failed" }))).toBe(
      "devices_load_failed"
    );
    expect(failedRequestCode(new TypeError("Failed to fetch"))).toBe("");
  });

  it("does not take a programming error for a lost connection", () => {
    expect(isNetworkFailure(new TypeError("Cannot read properties of undefined"))).toBe(false);
    expect(isNetworkFailure(serverFailure(503, {}))).toBe(false);
    expect(isNetworkFailure({ error: "rate_limited" })).toBe(false);
  });
});
