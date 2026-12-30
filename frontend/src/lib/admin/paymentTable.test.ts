import { describe, expect, it } from "vitest";

import {
  paymentAmountDisplay,
  paymentDescriptionDisplay,
  paymentDiscountDisplay,
  paymentHistoryPurchase,
  paymentProviderDisplay,
  paymentPurchaseDisplay,
  paymentTransactionCopyValue,
  paymentTransactionId,
} from "./paymentTable";
import { createI18n } from "../webapp/i18n";
import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

const money = (value: number, currency?: string | null): string =>
  `${value.toFixed(2)} ${currency || ""}`.trim();

describe("subscription day payment amount", () => {
  it.each(["ru", "en"])("shows the separate non-money amount in %s", (language) => {
    const { t } = createI18n({ messages: { ru, en }, defaultLang: language });
    const at = (key: string, params = {}) => t(`admin_${key}`, params);
    expect(
      paymentAmountDisplay({ amount: 0, currency: "RUB", subscription_days_spent: 7 }, money, at)
    ).toBe(language === "ru" ? "0.00 RUB · 7 дн." : "0.00 RUB · 7 days");
    expect(paymentAmountDisplay({ amount: 190, currency: "RUB" }, money, at)).toBe("190.00 RUB");
  });
});

describe("paymentDescriptionDisplay", () => {
  it.each([
    ["ru", "Пакет трафика 10 ГБ (обычный)", "Пакет трафика 12.5 ГБ (премиум)"],
    ["en", "Traffic package 10 GB (standard)", "Traffic package 12.5 GB (premium)"],
  ])("uses the admin catalog for %s descriptions", (language, regular, premium) => {
    const { t } = createI18n({ messages: { ru, en }, defaultLang: language });
    const at = (key: string, params: Record<string, unknown> = {}, fallback = "") =>
      t(`admin_${key}`, params, fallback);

    expect(paymentDescriptionDisplay({ traffic_regular_gb: 10 }, at)).toBe(regular);
    expect(paymentDescriptionDisplay({ traffic_premium_gb: 12.5 }, at)).toBe(premium);
    expect(paymentDescriptionDisplay({ description: "Manual" }, at)).toBe("Manual");
    expect(
      paymentDescriptionDisplay({ sale_mode: "balance_topup", description: "Balance top-up" }, at)
    ).toBe(language === "ru" ? "Пополнение баланса" : "Balance top-up");
  });
});

describe("paymentDiscountDisplay", () => {
  it("shows the frozen discount amount and promo percentage", () => {
    expect(
      paymentDiscountDisplay(
        { checkout_discount_amount: 250, promo_discount_percent: 25, currency: "RUB" },
        money
      )
    ).toBe("−250.00 RUB (25%)");
  });

  it("shows a percentage when no absolute discount was stored", () => {
    expect(paymentDiscountDisplay({ promo_discount_percent: 12.5 }, money)).toBe("−12.5%");
  });

  it("uses an empty marker when no discount was applied", () => {
    expect(paymentDiscountDisplay({}, money)).toBe("—");
  });
});

describe("paymentProviderDisplay", () => {
  it("uses dedicated emoji for promo and partner balance payments", () => {
    expect(paymentProviderDisplay("promo")).toEqual({
      label: "promo",
      logoUrl: "",
      fallbackEmoji: "🎁",
    });
    expect(paymentProviderDisplay("partner_balance")).toEqual({
      label: "balance",
      logoUrl: "",
      fallbackEmoji: "💸",
    });
  });

  it("keeps provider logos and uses a receipt for missing or failed logos", () => {
    expect(paymentProviderDisplay("yookassa")).toEqual({
      label: "YooKassa",
      logoUrl: "/provider-logos/yookassa.png",
      fallbackEmoji: "🧾",
    });
    expect(paymentProviderDisplay("rollypay_subscription")).toEqual({
      label: "RollyPay Subscription",
      logoUrl: "/provider-logos/rollypay.png",
      fallbackEmoji: "🧾",
    });
    expect(paymentProviderDisplay("custom_provider")).toEqual({
      label: "custom_provider",
      logoUrl: "",
      fallbackEmoji: "🧾",
    });
  });
});

describe("paymentPurchaseDisplay", () => {
  const at = (_key: string, _params: Record<string, unknown> = {}, fallback = "") => fallback;

  it("shows renewal checkout add-ons as one compact list", () => {
    const items = paymentPurchaseDisplay(
      {
        purchases: [
          { kind: "traffic", amount: 150, unit: "gb", scope: "regular", mode: "limit" },
          { kind: "traffic", amount: 30, unit: "gb", scope: "premium", mode: "limit" },
          { kind: "hwid_devices", amount: 2, unit: "device", mode: "limit" },
        ],
      },
      at
    );

    expect(items.map((item) => item.label)).toEqual([
      "Traffic limit · 150 GB",
      "Premium limit · 30 GB",
      "Devices · +2",
    ]);
    expect(items.map((item) => item.mode)).toEqual(["limit", "limit", "limit"]);
  });

  it("keeps legacy standalone top-ups visible", () => {
    expect(
      paymentPurchaseDisplay({ traffic_premium_gb: 12.5, purchased_hwid_devices: 1 }, at).map(
        (item) => item.label
      )
    ).toEqual(["Premium · +12.5 GB", "Devices · +1"]);
  });
});

describe("paymentHistoryPurchase", () => {
  const at = (_key: string, _params: Record<string, unknown> = {}, fallback = "") => fallback;
  const shown = (payment: Parameters<typeof paymentHistoryPurchase>[0]) => {
    const { title, addons } = paymentHistoryPurchase(payment, at);
    return [title, ...addons.map((item) => item.label)];
  };

  it("puts the add-ons under the words of the payment", () => {
    expect(
      shown({
        description: "Standard · 1 month",
        purchases: [{ kind: "hwid_devices", amount: 2, unit: "device", mode: "limit" }],
      })
    ).toEqual(["Standard · 1 month", "Devices · +2"]);
  });

  it("names a package of traffic once and keeps what else was bought", () => {
    expect(shown({ traffic_regular_gb: 50 })).toEqual(["Traffic package 50 GB (standard)"]);
    expect(shown({ traffic_premium_gb: 5, purchased_hwid_devices: 1 })).toEqual([
      "Traffic package 5 GB (premium)",
      "Devices · +1",
    ]);
    expect(shown({ traffic_regular_gb: 50, traffic_premium_gb: 5 })).toEqual([
      "",
      "Traffic · +50 GB",
      "Premium · +5 GB",
    ]);
  });

  it.each([ru, en])("localizes traffic once and preserves device descriptions", (locale) => {
    const receipt = locale.payment_description_traffic.replace("{traffic_gb}", "50");
    const translate = (key: string, params: Record<string, unknown> = {}, fallback = "") =>
      key === "payments_desc_traffic_package_regular"
        ? locale.wa_payment_history_desc_traffic_package_regular.replace("{gb}", String(params.gb))
        : fallback;
    const payment = { traffic_regular_gb: 50, description: receipt };
    const purchase = paymentHistoryPurchase(payment, translate);
    expect(purchase.title).toContain(receipt);
    expect(purchase.addons).toHaveLength(0);
    // The receipt can be in a different language from the current cabinet.
    expect(shown(payment)).toEqual(["Traffic package 50 GB (standard)"]);

    const description = locale.payment_description_hwid_devices.replace("{count}", "2");
    const devices = { sale_mode: "hwid_devices@standard", purchased_hwid_devices: 2, description };
    expect(shown(devices)).toEqual([description]);
    expect(shown({ ...devices, description: "Extra slots" })).toEqual([
      "Extra slots",
      "Devices · +2",
    ]);
    expect(shown({ ...devices, purchased_hwid_devices: 3 })).toEqual([description, "Devices · +3"]);
    expect(shown({ ...devices, sale_mode: "subscription@standard" })).toEqual([
      description,
      "Devices · +2",
    ]);
  });

  it("keeps a different top-up and a limit in the same scope as the package", () => {
    const traffic = { kind: "traffic", scope: "premium", unit: "gb" };
    expect(
      shown({
        traffic_premium_gb: 5,
        purchases: [
          { ...traffic, amount: 5, mode: "topup" },
          { ...traffic, amount: 10, mode: "topup" },
          { ...traffic, amount: 5, mode: "limit" },
        ],
      })
    ).toEqual(["Traffic package 5 GB (premium)", "Premium · +10 GB", "Premium limit · 5 GB"]);
  });

  it("has no words for add-ons alone and nothing for an unnamed payment", () => {
    expect(shown({ purchased_hwid_devices: 1 })).toEqual(["", "Devices · +1"]);
    expect(shown({})).toEqual([""]);
  });
});

describe("paymentTransactionId", () => {
  const sampleHash = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071";

  it("prefers the hashed transaction_id over sequential payment_id", () => {
    expect(paymentTransactionId({ payment_id: 42, transaction_id: sampleHash })).toBe(sampleHash);
    expect(paymentTransactionId({ transaction_id: sampleHash }, "short")).toBe("dff9989138c1…");
    expect(paymentTransactionId({ payment_id: 42 }, "short")).toBe("#42");
    expect(paymentTransactionCopyValue({ payment_id: 42, transaction_id: sampleHash })).toBe(
      sampleHash
    );
  });

  it("falls back to payment_id when transaction_id is absent", () => {
    expect(paymentTransactionId({ payment_id: 42, transaction_id: null })).toBe("#42");
    expect(paymentTransactionCopyValue({ payment_id: 42, transaction_id: "   " })).toBe(42);
    expect(paymentTransactionId(null)).toBe("");
    expect(paymentTransactionCopyValue(null)).toBeUndefined();
  });
});
