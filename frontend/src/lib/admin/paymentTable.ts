import { paymentProviderName } from "../paymentProviderNames";

export const paymentTableLayout = {
  columnWidths: ["12%", "15%", "14%", "9%", "8%", "11%", "11%", "9%", "11%"],
  minWidth: "0px",
};

export type PaymentIdentityRow = {
  payment_id?: number | null;
  transaction_id?: string | null;
};

export function paymentTransactionId(
  payment: PaymentIdentityRow | null | undefined,
  format: "full" | "short" = "full"
): string {
  const hash = payment?.transaction_id?.trim();
  if (hash && format === "short" && hash.length > 12) return `${hash.slice(0, 12)}…`;
  if (hash) return hash;
  if (payment?.payment_id != null) return `#${payment.payment_id}`;
  return "";
}

export function paymentTransactionCopyValue(
  payment: PaymentIdentityRow | null | undefined
): string | number | undefined {
  const hash = payment?.transaction_id?.trim();
  if (hash) return hash;
  return payment?.payment_id ?? undefined;
}

type PaymentDescriptionRow = {
  sale_mode?: string | null;
  description?: string | null;
  traffic_premium_gb?: number | string | null;
  traffic_regular_gb?: number | string | null;
};

type PaymentPurchase = {
  kind?: string | null;
  amount?: number | string | null;
  unit?: string | null;
  scope?: string | null;
  mode?: string | null;
};

export type PaymentPurchasesRow = PaymentDescriptionRow & {
  purchases?: PaymentPurchase[] | null;
  purchased_hwid_devices?: number | string | null;
};

export type PaymentPurchaseDisplay = {
  key: string;
  amount: number;
  label: string;
  mode: "limit" | "topup";
  tone: "regular" | "premium" | "devices" | "other";
};

type PaymentDiscountRow = {
  checkout_discount_amount?: number | string | null;
  promo_discount_percent?: number | string | null;
  currency?: string | null;
};

type MoneyFormatter = (value: number, currency?: string | null) => string;

export function paymentAmountDisplay(
  payment: { amount?: number; currency?: string | null; subscription_days_spent?: number | null },
  fmtMoney: MoneyFormatter,
  at: TranslateFn
): string {
  const amount = payment.amount == null ? "—" : fmtMoney(payment.amount, payment.currency);
  const days = Number(payment.subscription_days_spent || 0);
  return Number.isInteger(days) && days > 0
    ? `${amount} · ${at("payments_subscription_days_spent", { days }, `${days} days`)}`
    : amount;
}

type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

const PAYMENT_PROVIDER_LOGO_FILES: Record<string, string> = {
  anore: "anore.png",
  cispay: "cispay.png",
  cloudpayments: "cloudpayments.png",
  cryptomus: "cryptomus.png",
  cryptopay: "cryptopay.png",
  freekassa: "freekassa.png",
  heleket: "heleket.png",
  lava: "lava.png",
  overpay: "overpay.png",
  pally: "pally.png",
  paykilla: "paykilla.png",
  platega: "platega.png",
  rivarapay: "rivarapay.png",
  rivarapay_crypto: "rivarapay.png",
  rivarapay_sbp: "rivarapay.png",
  rollypay: "rollypay.png",
  severpay: "severpay.png",
  stars: "telegram-stars.png",
  stripe: "stripe.png",
  telegram_stars: "telegram-stars.png",
  tribute: "tribute.png",
  wata: "wata.png",
  yookassa: "yookassa.png",
};

export type PaymentProviderDisplay = {
  label: string;
  logoUrl: string;
  fallbackEmoji: string;
};

export function paymentProviderDisplay(
  provider: string | null | undefined
): PaymentProviderDisplay {
  const rawLabel = String(provider || "").trim();
  const providerKey = rawLabel
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  const logoKey = providerKey.startsWith("anore")
    ? "anore"
    : providerKey.startsWith("cispay")
      ? "cispay"
      : providerKey.startsWith("cryptomus")
        ? "cryptomus"
        : providerKey.startsWith("platega")
          ? "platega"
          : providerKey.startsWith("rollypay")
            ? "rollypay"
            : providerKey.startsWith("wata")
              ? "wata"
              : providerKey;
  const logoFile = PAYMENT_PROVIDER_LOGO_FILES[logoKey];

  if (providerKey === "promo" || providerKey === "admin_gift") {
    return { label: rawLabel || "promo", logoUrl: "", fallbackEmoji: "🎁" };
  }
  if (providerKey === "partner_balance") {
    return { label: "balance", logoUrl: "", fallbackEmoji: "💸" };
  }
  if (providerKey === "offline") {
    return { label: rawLabel, logoUrl: "", fallbackEmoji: "🤝" };
  }
  if (providerKey === "subscription_days") {
    return { label: rawLabel, logoUrl: "", fallbackEmoji: "📅" };
  }
  return {
    label: rawLabel ? paymentProviderName(providerKey) || rawLabel : "—",
    logoUrl: logoFile ? `/provider-logos/${logoFile}` : "",
    fallbackEmoji: "🧾",
  };
}

/** Human provider name shared by the payments table cell and the payment dialog. */
export function paymentProviderLabel(
  provider: string | null | undefined,
  at: (key: string, params?: Record<string, unknown>, fallback?: string) => string
): string {
  if (provider === "admin_gift") return at("gifts_source_admin", {}, "From administrator");
  if (provider === "subscription_days") {
    return at("payments_provider_subscription_days", {}, "Subscription days");
  }
  if (provider === "user_balance") {
    return at("payments_provider_user_balance", {}, "Main balance");
  }
  if (provider === "partner_balance") {
    return at("payments_provider_partner_balance", {}, "Partner balance");
  }
  if (provider === "promo") return at("payments_provider_promo", {}, "Activation code");
  if (provider === "offline") return at("payments_provider_offline", {}, "Outside the shop");
  return paymentProviderDisplay(provider).label;
}

function formatGbAmountPlain(value: number | string | null | undefined): string {
  if (value == null || value === "") return "";
  const amount = Number(value);
  if (Number.isNaN(amount)) return "";
  if (Math.abs(amount - Math.round(amount)) < 1e-9) return String(Math.round(amount));
  return String(Math.round(amount * 100) / 100);
}

export function formatPaymentTrafficGb(value: number | string | null | undefined): string {
  const amount = formatGbAmountPlain(value);
  return amount ? `${amount} GB` : "—";
}

function fallbackPurchases(payment: PaymentPurchasesRow): PaymentPurchase[] {
  const purchases: PaymentPurchase[] = [];
  if (payment.traffic_regular_gb != null) {
    purchases.push({
      kind: "traffic",
      amount: payment.traffic_regular_gb,
      unit: "gb",
      scope: "regular",
      mode: "topup",
    });
  }
  if (payment.traffic_premium_gb != null) {
    purchases.push({
      kind: "traffic",
      amount: payment.traffic_premium_gb,
      unit: "gb",
      scope: "premium",
      mode: "topup",
    });
  }
  if (payment.purchased_hwid_devices != null && Number(payment.purchased_hwid_devices) > 0) {
    purchases.push({
      kind: "hwid_devices",
      amount: payment.purchased_hwid_devices,
      unit: "device",
      mode: "topup",
    });
  }
  return purchases;
}

export function paymentPurchaseDisplay(
  payment: PaymentPurchasesRow,
  at: TranslateFn
): PaymentPurchaseDisplay[] {
  const source = payment.purchases?.length ? payment.purchases : fallbackPurchases(payment);
  return source.flatMap((purchase, index) => {
    const amount = formatGbAmountPlain(purchase.amount);
    if (!amount) return [];
    const kind = String(purchase.kind || "").toLowerCase();
    const scope = String(purchase.scope || "").toLowerCase();
    const mode = String(purchase.mode || "topup").toLowerCase();
    const displayMode: PaymentPurchaseDisplay["mode"] = mode === "limit" ? "limit" : "topup";
    let label: string;
    let tone: PaymentPurchaseDisplay["tone"];

    if (kind === "traffic" && mode === "limit" && scope === "premium") {
      label = at("payments_purchase_premium_limit", { amount }, `Premium limit · ${amount} GB`);
      tone = "premium";
    } else if (kind === "traffic" && mode === "limit") {
      label = at("payments_purchase_regular_limit", { amount }, `Traffic limit · ${amount} GB`);
      tone = "regular";
    } else if (kind === "traffic" && scope === "premium") {
      label = at("payments_purchase_premium_traffic", { amount }, `Premium · +${amount} GB`);
      tone = "premium";
    } else if (kind === "traffic") {
      label = at("payments_purchase_regular_traffic", { amount }, `Traffic · +${amount} GB`);
      tone = "regular";
    } else if (kind === "hwid_devices") {
      label = at("payments_purchase_devices", { amount }, `Devices · +${amount}`);
      tone = "devices";
    } else {
      const unit = String(purchase.unit || "").trim();
      label = at(
        "payments_purchase_other",
        { kind: kind || "other", amount, unit },
        `${kind || "Other"} · ${amount}${unit ? ` ${unit}` : ""}`
      );
      tone = "other";
    }

    return [
      {
        key: `${kind || "other"}-${scope || "all"}-${displayMode}-${index}`,
        amount: Number(purchase.amount),
        label,
        mode: displayMode,
        tone,
      },
    ];
  });
}

/** Suppress only the top-up already named by the purchase, never a subscription limit. */
export function paymentHistoryPurchase(
  payment: PaymentPurchasesRow,
  at: TranslateFn
): { title: string; addons: PaymentPurchaseDisplay[] } {
  const description = paymentDescriptionDisplay(payment, at);
  const title = description === "—" ? "" : description;
  const addons = paymentPurchaseDisplay(payment, at);
  const saleMode = payment.sale_mode?.split(/[@|]/, 1)[0].toLowerCase() ?? "";
  const regular = payment.traffic_regular_gb != null;
  if (saleMode !== "balance_topup" && regular !== (payment.traffic_premium_gb != null)) {
    const gb = Number(payment.traffic_regular_gb ?? payment.traffic_premium_gb);
    const duplicate = addons.findIndex(
      (item) =>
        item.mode === "topup" &&
        item.tone === (regular ? "regular" : "premium") &&
        item.amount === gb
    );
    if (duplicate >= 0) addons.splice(duplicate, 1);
  } else if (["hwid_device", "hwid_devices", "hwid_devices_renewal"].includes(saleMode)) {
    // The device receipt ends in "+N"; a custom title may omit the quantity.
    const count = Number(title.match(/\+(\d+)$/)?.[1]);
    const duplicate = addons.findIndex(
      (item) => item.mode === "topup" && item.tone === "devices" && item.amount === count
    );
    if (duplicate >= 0) addons.splice(duplicate, 1);
  }
  return { title, addons };
}

const SALE_MODE_LABELS: Record<string, [key: string, fallback: string]> = {
  subscription: ["sale_mode_subscription", "Subscription"],
  tariff_upgrade: ["sale_mode_tariff_upgrade", "Tariff change"],
  traffic: ["sale_mode_traffic", "Traffic package"],
  traffic_package: ["sale_mode_traffic", "Traffic package"],
  topup: ["sale_mode_traffic", "Traffic package"],
  premium_topup: ["sale_mode_premium_traffic", "Premium traffic"],
  hwid_device: ["sale_mode_devices", "Devices"],
  hwid_devices: ["sale_mode_devices", "Devices"],
  hwid_devices_renewal: ["sale_mode_devices_renewal", "Device renewal"],
  balance_topup: ["payments_desc_balance_topup", "Balance top-up"],
};

/** "subscription@standard" → "Subscription"; an unknown sale type is shown as it is. */
export function paymentSaleModeLabel(saleMode: string | null | undefined, at: TranslateFn): string {
  const base = saleMode?.split(/[@|]/, 1)[0].toLowerCase() ?? "";
  const label = Object.hasOwn(SALE_MODE_LABELS, base) ? SALE_MODE_LABELS[base] : null;
  return label ? at(label[0], {}, label[1]) : saleMode || "";
}

export function paymentDescriptionDisplay(payment: PaymentDescriptionRow, at: TranslateFn): string {
  if (payment.sale_mode === "balance_topup") {
    return at("payments_desc_balance_topup", {}, "Balance top-up");
  }
  const regularGb = payment.traffic_regular_gb;
  const premiumGb = payment.traffic_premium_gb;
  if (regularGb != null && premiumGb == null) {
    const gb = formatGbAmountPlain(regularGb);
    return at(
      "payments_desc_traffic_package_regular",
      { gb },
      `Traffic package ${gb} GB (standard)`
    );
  }
  if (premiumGb != null && regularGb == null) {
    const gb = formatGbAmountPlain(premiumGb);
    return at(
      "payments_desc_traffic_package_premium",
      { gb },
      `Traffic package ${gb} GB (premium)`
    );
  }
  const raw = payment.description && String(payment.description).trim();
  return raw || "—";
}

export function paymentDiscountDisplay(
  payment: PaymentDiscountRow,
  fmtMoney: MoneyFormatter
): string {
  const amount = Number(payment.checkout_discount_amount || 0);
  const percent = Number(payment.promo_discount_percent || 0);
  const percentLabel = percent > 0 ? `${Math.round(percent * 100) / 100}%` : "";
  if (amount > 0) {
    const amountLabel = `−${fmtMoney(amount, payment.currency)}`;
    return percentLabel ? `${amountLabel} (${percentLabel})` : amountLabel;
  }
  return percentLabel ? `−${percentLabel}` : "—";
}
