import { describe, expect, it } from "vitest";

import {
  formatPromoTariffPreview,
  formatPromoTariffSuccess,
  promoTariffPreviewFromPayload,
} from "./promoTariffPreview.js";

const t = (key: string, params: Record<string, unknown> = {}) =>
  `${key}:${Object.entries(params)
    .map(([name, value]) => `${name}=${String(value)}`)
    .join("|")}`;

const payload = {
  requires_confirmation: true,
  source_tariff_name: "Basic & Co",
  target_tariff_name: "Pro <Max>",
  devices_limit: 5,
  traffic_limit_gb: 200,
  end_date: "2026-12-30T21:30:00+00:00",
};

function previewOf(value: Record<string, unknown>) {
  const preview = promoTariffPreviewFromPayload(value);
  if (!preview) throw new Error("expected upgrade terms");
  return preview;
}

describe("promoTariffPreview", () => {
  it("keeps tariff names as plain text and formats the expiry for the reader", () => {
    const text = formatPromoTariffPreview(previewOf(payload), t, "en");
    const expiry = new Intl.DateTimeFormat("en", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(payload.end_date));
    expect(text).toContain("source=Basic & Co|target=Pro <Max>|devices=5");
    expect(text).toMatch(/traffic=200 \S+\|/);
    expect(text).toContain(`expiry=${expiry}`);
    expect(text).not.toContain("&amp;");
  });

  it("says unlimited when the target tariff has no device or traffic cap", () => {
    const preview = previewOf({ ...payload, devices_limit: null, traffic_limit_gb: null });
    const text = formatPromoTariffPreview(preview, t, "en");
    expect(text).toContain("devices=wa_promo_tariff_unlimited:|");
    expect(text).toContain("traffic=wa_promo_tariff_unlimited:|");
  });

  it("names the new plan and shows the expiry for the reader after the upgrade", () => {
    const success = {
      target_tariff_key: "premium",
      target_tariff_name: "Pro <Max>",
      end_date: payload.end_date,
      end_date_text: "30.12.2026 21:30",
    };
    const expiry = new Intl.DateTimeFormat("ru", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(payload.end_date));
    expect(formatPromoTariffSuccess(success, t, "ru")).toBe(
      `wa_promo_tariff_success:tariff=Pro <Max>|date=${expiry}`
    );
    expect(
      formatPromoTariffSuccess(
        { target_tariff_key: "premium", end_date_text: "30.12.2026" },
        t,
        "ru"
      )
    ).toBe("wa_promo_tariff_success:tariff=premium|date=30.12.2026");
  });

  it("falls back to the server message when the raw fields are missing", () => {
    expect(promoTariffPreviewFromPayload({ requires_confirmation: true, message: "x" })).toBeNull();
    expect(promoTariffPreviewFromPayload({ ...payload, end_date: "soon" })).toBeNull();
  });
});
