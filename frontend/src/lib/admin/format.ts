export { structuredCloneSafe } from "../safeClone.js";

type SelectOption = {
  label: string;
  value: string;
};

export type PaymentStatusVariant = "danger" | "success" | "warning" | "muted";

/** Keep the distinguishing suffix visible in narrow admin tables. */
export function compactUserId(id: string): string {
  return id.length > 18 ? `${id.slice(0, 5)}…${id.slice(-6)}` : id;
}

function dateInput(value: unknown): string | number | Date {
  return value instanceof Date || typeof value === "number" ? value : String(value);
}

export function pretty(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

export function fmtDate(value: unknown): string {
  if (!value) return "—";
  try {
    return new Date(dateInput(value)).toLocaleString("ru-RU");
  } catch {
    return String(value);
  }
}

/** Date and minutes for timestamps that arrive as ISO strings; unparsable text is kept. */
export function fmtDateTime(value: unknown): string {
  if (!value) return "—";
  const date = new Date(dateInput(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function fmtDateShort(value: unknown): string {
  if (!value) return "—";
  try {
    return new Date(dateInput(value)).toLocaleDateString("ru-RU");
  } catch {
    return String(value);
  }
}

/** Groups thousands with a no-break space; always two decimals, since payments
    are not always whole amounts and columns of money must line up. */
export function fmtAmount(amount: unknown): string {
  const num = Number(amount || 0);
  const fixed = num.toFixed(2);
  const [integer, fraction] = fixed.split(".");
  const sign = integer.startsWith("-") ? "-" : "";
  const digits = sign ? integer.slice(1) : integer;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
  return `${sign}${grouped}.${fraction}`;
}

/** Share as "48%" or "81.9%": the dot decimal and no space, like the dashboard badges. */
export function fmtPercent(ratio: unknown, digits = 1): string {
  const value = Number(ratio);
  if (!Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits).replace(/\.0+$/, "")}%`;
}

/** The sign an admin sees next to an amount: "₽" for RUB, the code itself otherwise. */
export function moneySymbol(currency?: string | null): string {
  const code = String(currency || "").trim();
  return code.toUpperCase() === "RUB" ? "₽" : code;
}

export function formatPaymentTotals(
  totals: Record<string, number> | undefined,
  format: (amount: number, currency: string) => string,
  legacyAmount: number | null | undefined,
  currency: string | null | undefined
): string {
  const entries = Object.entries(totals ?? {});
  return entries.length
    ? entries.map(([code, amount]) => format(amount, code)).join(" + ")
    : format(legacyAmount ?? 0, currency || "RUB");
}

export function fmtMoney(amount: unknown, currency?: string | null): string {
  return `${fmtAmount(amount)}\u00a0${moneySymbol(currency)}`.trim();
}

/** Days or gigabytes as "3.5" or "1 024": a dot decimal like the inputs, no trailing zeros,
    thousands grouped with a no-break space. */
export function fmtQuantity(value: unknown, digits = 3): string {
  const num = Number(value || 0);
  if (!Number.isFinite(num)) return "—";
  const fixed = num.toFixed(digits);
  const [integer, fraction = ""] = (digits > 0 ? fixed.replace(/\.?0+$/, "") : fixed).split(".");
  const sign = integer.startsWith("-") ? "-" : "";
  const grouped = (sign ? integer.slice(1) : integer).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
  return `${sign}${grouped}${fraction ? "." + fraction : ""}`;
}

export function fmtTrafficBytes(value: unknown): string {
  const bytes = Number(value || 0);
  if (!bytes || bytes <= 0) return "0 GB";
  const gb = bytes / 1073741824;
  const formatted = gb >= 10 ? gb.toFixed(1) : gb.toFixed(2);
  return `${formatted.replace(/\.0+$/, "").replace(/(\.\d*[1-9])0+$/, "$1")} GB`;
}

export function trafficPercentValue(used: unknown, limit: unknown): number {
  const usedBytes = Number(used || 0);
  const limitBytes = Number(limit || 0);
  if (!limitBytes || limitBytes <= 0) return 0;
  return Math.max(0, Math.min(100, Math.round((usedBytes / limitBytes) * 100)));
}

export function trafficLeftLabel(used: unknown, limit: unknown): string {
  const limitBytes = Number(limit || 0);
  if (!limitBytes || limitBytes <= 0) return "No limit";
  return fmtTrafficBytes(Math.max(0, limitBytes - Number(used || 0)));
}

export function trafficOfLabel(used: unknown, limit: unknown): string {
  const limitBytes = Number(limit || 0);
  if (!limitBytes || limitBytes <= 0) return `${fmtTrafficBytes(used)} / no limit`;
  return `${fmtTrafficBytes(used)} / ${fmtTrafficBytes(limit)}`;
}

/** Mirrors the "awaiting" and "processing" statuses of `db/payment_history.py`. */
const WAITING_PAYMENT_STATUSES = new Set([
  "active",
  "created",
  "new",
  "open",
  "waiting",
  "process",
  "processing",
  "paying",
  "authorized",
  "awaitingauthentication",
  "waiting_for_capture",
  "underpaid",
  "refunding",
]);

/** The provider still waits for the customer or is processing the payment. */
export function isPendingPayment(status: string): boolean {
  return status.startsWith("pending") || WAITING_PAYMENT_STATUSES.has(status);
}

export function paymentStatusVariant(status: unknown): PaymentStatusVariant {
  // Providers send statuses in either case ("PENDING"), like paymentStatusLabel accepts.
  const value = String(status || "")
    .trim()
    .toLowerCase();
  if (value === "succeeded" || value === "paid") return "success";
  if (value === "succeeded_pending_finalization" || value === "succeeded_pending_review") {
    return "warning";
  }
  if (isPendingPayment(value)) return "warning";
  // A canceled, expired or refunded payment is a closed outcome, not an error.
  if (
    ["canceled", "cancelled", "pre_cancelled", "expired", "refunded", "reversed"].includes(value)
  ) {
    return "muted";
  }
  return "danger";
}

export function paymentStatusLabel(
  status: unknown,
  at: (key: string, params?: Record<string, unknown>, fallback?: string) => string
): string {
  if (status === "succeeded_pending_finalization" || status === "succeeded_pending_review") {
    return at(`payment_status_${status}`);
  }
  const raw = String(status || "").trim();
  const value = raw.toLowerCase();
  if (!value) return "—";
  if (value === "succeeded" || value === "paid") return at("payment_status_succeeded", {}, "Paid");
  if (value === "refunded" || value === "reversed")
    return at("payment_status_refunded", {}, "Refunded");
  if (value === "expired") return at("payment_status_expired", {}, "Expired");
  if (value === "canceled" || value === "cancelled" || value === "pre_cancelled") {
    return at("payment_status_canceled", {}, "Canceled");
  }
  if (value === "failed" || value.startsWith("failed_")) {
    return at("payment_status_failed", {}, "Failed");
  }
  if (isPendingPayment(value)) return at("payment_status_pending", {}, "Pending");
  return raw;
}

export function optionLabel(options: readonly SelectOption[], value: string): string {
  return options.find((option) => option.value === value)?.label || value;
}
