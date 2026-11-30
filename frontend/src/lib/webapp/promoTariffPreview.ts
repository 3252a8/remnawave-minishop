import { formatTrafficGb } from "./formatters.js";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

/** Upgrade terms a tariff promo code shows before it is spent. */
export type PromoTariffPreview = {
  sourceName: string;
  targetName: string;
  devicesLimit: number | null;
  trafficLimitGb: number | null;
  endDate: string;
};

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function positiveOrNull(value: unknown): number | null {
  const numeric = typeof value === "number" ? value : Number.NaN;
  return Number.isFinite(numeric) && numeric > 0 ? numeric : null;
}

/** Reads the raw fields of a `requires_confirmation` answer; null when any is missing. */
export function promoTariffPreviewFromPayload(
  payload: Record<string, unknown>
): PromoTariffPreview | null {
  const preview = {
    sourceName: text(payload.source_tariff_name),
    targetName: text(payload.target_tariff_name),
    devicesLimit: positiveOrNull(payload.devices_limit),
    trafficLimitGb: positiveOrNull(payload.traffic_limit_gb),
    endDate: text(payload.end_date),
  };
  if (!preview.sourceName || !preview.targetName) return null;
  if (!Number.isFinite(new Date(preview.endDate).getTime())) return null;
  return preview;
}

function expiryText(isoDate: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(isoDate)
  );
}

/** The confirmation text with the expiry in the reader's language and time zone. */
export function formatPromoTariffPreview(
  preview: PromoTariffPreview,
  t: Translate,
  locale: string
): string {
  const unlimited = t("wa_promo_tariff_unlimited");
  return t("wa_promo_tariff_confirm_details", {
    source: preview.sourceName,
    target: preview.targetName,
    devices: preview.devicesLimit ?? unlimited,
    traffic: preview.trafficLimitGb === null ? unlimited : formatTrafficGb(preview.trafficLimitGb),
    expiry: expiryText(preview.endDate, locale),
  });
}

/**
 * The text after a confirmed upgrade: the plan's name and the expiry in the reader's
 * language and time zone. Older answers without them fall back to the key and server text.
 */
export function formatPromoTariffSuccess(
  payload: Record<string, unknown>,
  t: Translate,
  locale: string
): string {
  const endDate = text(payload.end_date);
  return t("wa_promo_tariff_success", {
    tariff: text(payload.target_tariff_name) || text(payload.target_tariff_key),
    date: Number.isFinite(new Date(endDate).getTime())
      ? expiryText(endDate, locale)
      : text(payload.end_date_text),
  });
}
