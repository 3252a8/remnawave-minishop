import { describe, expect, it } from "vitest";

import { adminErrorMessage, adminLoadErrorMessage } from "./errors.js";

const messages: Record<string, string> = {
  error_payment_api_origin: "Pin the payment API origin in the operator configuration",
  error_image_dimensions: "Image dimensions are not supported",
  error_image_type: "Image type is not supported",
  error_advertiser_not_found: "Advertiser not found. Copy the internal ID from the user card.",
  error_invalid_audience:
    "The recipient was not found. Refresh or reopen the user card and try again.",
  error_tariff_change_failed: "Tariff sync failed",
  error_tribute_recurring_conflict: "Cancel in Tribute and wait for the cancellation webhook",
  error_network: "Translated: no connection",
  error_service_unavailable: "Translated: service unavailable",
  load_failed: "Translated: failed to load data",
};

function at(key: string, vars: Record<string, unknown> = {}, fallback = ""): string {
  if (key === "error_with_details") return `${vars.message}: ${vars.details}`;
  return messages[key] || fallback || key;
}

describe("adminErrorMessage", () => {
  it("explains a payment API origin restriction", () => {
    expect(adminErrorMessage("unapproved_payment_api_origin", at)).toBe(
      messages.error_payment_api_origin
    );
  });
  it("explains how to resolve a Tribute tariff conflict", () => {
    const error = Object.assign(new Error("conflict"), {
      status: 409,
      payload: { ok: false, error: "tribute_recurring_conflict" },
    });
    expect(adminErrorMessage(error, at)).toBe(messages.error_tribute_recurring_conflict);
  });

  it("keeps known flat API errors readable", () => {
    expect(
      adminErrorMessage(
        { error: "unsupported_image", message: "image/tiff" },
        at,
        "Broadcast failed"
      )
    ).toBe("Image type is not supported: image/tiff");
  });

  it("explains an invalid direct-message audience", () => {
    expect(adminErrorMessage({ error: "invalid_audience" }, at, "Broadcast failed")).toBe(
      "The recipient was not found. Refresh or reopen the user card and try again."
    );
  });

  it("explains which ID to use when the advertiser is missing", () => {
    expect(adminErrorMessage({ ok: false, error: "advertiser_not_found" }, at)).toBe(
      messages.error_advertiser_not_found
    );
  });

  it("extracts a code and reason from nested error objects", () => {
    expect(
      adminErrorMessage(
        {
          error: {
            code: "image_dimensions",
            message: "12000×12000 exceeds the supported size",
          },
        },
        at,
        "Broadcast failed"
      )
    ).toBe("Image dimensions are not supported: 12000×12000 exceeds the supported size");
  });

  it("summarizes structured validation details", () => {
    expect(
      adminErrorMessage(
        { detail: [{ msg: "Image is empty" }, { message: "Choose another file" }] },
        at,
        "Broadcast failed"
      )
    ).toBe("Image is empty; Choose another file");
  });

  it("uses the requested fallback instead of stringifying unknown objects", () => {
    const message = adminErrorMessage({}, at, "Broadcast failed");

    expect(message).toBe("Broadcast failed");
    expect(message).not.toBe("[object Object]");
  });

  it("reads the API error payload attached to a failed HTTP response", () => {
    const error = Object.assign(new Error("service_unavailable"), {
      status: 500,
      payload: { ok: false, error: "tariff_change_failed" },
    });

    expect(adminErrorMessage(error, at)).toBe("Tariff sync failed");
  });
});

function serverFailure(status: number, payload: unknown): Error {
  return Object.assign(new Error("service_unavailable"), { status, payload });
}

describe("admin request failures", () => {
  it("shows one common text when the server could not be reached", () => {
    const timeout = Object.assign(new Error("api_request_timeout"), { name: "TimeoutError" });
    for (const failure of [
      new TypeError("Failed to fetch"),
      new TypeError("Load failed"),
      new TypeError("Failed to fetch dynamically imported module: /assets/UsersSection.js"),
      timeout,
    ]) {
      expect(adminErrorMessage(failure, at, "Broadcast failed")).toBe(messages.error_network);
      expect(adminLoadErrorMessage(failure, at)).toBe(messages.error_network);
    }
  });

  it("uses the caller's translated text instead of an unknown bare code", () => {
    expect(adminErrorMessage({ ok: false, error: "stats_failed" }, at, "Translated")).toBe(
      "Translated"
    );
    expect(adminErrorMessage(new Error("admin_section_component_missing:users"), at, "T")).toBe(
      "T"
    );
    // Without a caller's text the code stays: it is still better than a bare "Error".
    expect(adminErrorMessage({ ok: false, error: "stats_failed" }, at)).toBe("stats_failed");
  });

  it("translates a load failure with an unknown code instead of the English server phrase", () => {
    for (const failure of [
      { ok: false, error: "users_query_failed", message: "Users query failed" },
      serverFailure(500, { ok: false, error: "logs_failed", message: "Logs query failed" }),
      serverFailure(502, {}),
      new Error("plugins_unavailable"),
      new TypeError("Cannot read properties of undefined (reading 'logs')"),
    ]) {
      expect(adminLoadErrorMessage(failure, at)).toBe(messages.load_failed);
      expect(adminLoadErrorMessage(failure, at, "Failed to load payment")).toBe(
        "Failed to load payment"
      );
    }
  });

  it("explains a load failure with a code the admin knows", () => {
    expect(adminLoadErrorMessage(serverFailure(503, { error: "service_unavailable" }), at)).toBe(
      messages.error_service_unavailable
    );
    expect(adminLoadErrorMessage({ ok: false, error: "tariff_change_failed" }, at)).toBe(
      messages.error_tariff_change_failed
    );
  });
});
