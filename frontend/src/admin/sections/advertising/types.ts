import { adminErrorMessage } from "$lib/admin/errors.js";
import { fmtDate, fmtMoney } from "$lib/admin/format.js";
import type { components } from "$lib/api/openapi.generated";

export type AdDetail = components["schemas"]["AdDetailOut"];
export type Translate = (
  key: string,
  params?: Record<string, unknown>,
  fallback?: string
) => string;
export type AdReportFilters = {
  periodMode: string;
  start: string;
  end: string;
  link: string;
  evidence: string;
  channel: string;
  currency: string;
};
export const NO_AD_REPORT_FILTERS: Readonly<AdReportFilters> = {
  periodMode: "events",
  start: "",
  end: "",
  link: "",
  evidence: "",
  channel: "",
  currency: "",
};
export type AdMutation =
  | "edit"
  | "archive"
  | "links"
  | "linkToggle"
  | "bindings"
  | "endBinding"
  | "spend"
  | "confirm"
  | "revert"
  | "candidates"
  | "decide";
export type Mutate = (
  action: AdMutation,
  body?: object,
  childId?: string | number
) => Promise<boolean>;

export function adMoney(
  amount: string | number | null | undefined,
  currency: string,
  scale = 2
): string {
  if (amount === null || amount === undefined) return "—";
  // Money with kopeck precision follows the admin format (two decimals, ₽).
  if (scale <= 2) return fmtMoney(Number(amount) / 10 ** scale, currency);
  if (typeof amount === "number" && !Number.isInteger(amount))
    return `${(amount / 10 ** scale).toLocaleString(undefined, { maximumFractionDigits: scale })} ${currency}`;
  const minor = BigInt(amount);
  const absolute = minor < 0n ? -minor : minor;
  const divisor = 10n ** BigInt(scale);
  const whole = (absolute / divisor).toLocaleString();
  const fraction = (absolute % divisor).toString().padStart(scale, "0").replace(/0+$/, "");
  const separator =
    new Intl.NumberFormat().formatToParts(1.1).find((part) => part.type === "decimal")?.value ||
    ".";
  return `${minor < 0n ? "-" : ""}${whole}${fraction ? separator + fraction : ""} ${currency}`;
}

/** Dates look the same as in every other admin list, whatever the browser's language is. */
export const adDate = fmtDate;

export function adError(value: unknown): string {
  if (!value || typeof value !== "object") return "";
  const record = value as Record<string, unknown>;
  return String(record.error || record.message || "");
}

/** Advertising codes an admin can act on; shared codes go through `adminErrorMessage`. */
const AD_ERROR_KEYS: Record<string, string> = {
  aggregate_import_cannot_identify_users: "ads_error_import_aggregate",
  ambiguous_import_match: "ads_error_import_match_taken",
  ambiguous_import_timestamp: "ads_error_import_timestamp",
  duplicate_ad_utm_rule: "ads_error_utm_rule_exists",
  duplicate_import: "ads_error_import_duplicate",
  duplicate_import_columns: "ads_error_import_columns",
  duplicate_import_interval: "ads_error_import_interval_duplicate",
  empty_import: "ads_error_import_empty",
  import_revision_requires_confirmation: "ads_error_import_revision",
  import_row_limit: "ads_error_import_row_limit",
  import_size_or_delimiter: "ads_error_import_size",
  incompatible_import_overlap: "ads_error_import_overlap",
  invalid_ad_amount: "ads_edit_cost_invalid",
  invalid_ad_amount_precision: "ads_error_amount_precision",
  invalid_ad_landing_path: "ads_error_landing_path",
  invalid_ad_period: "ads_error_period",
  invalid_ad_start_param: "ads_error_start_param",
  invalid_ad_utm: "ads_error_utm",
  invalid_import_advertisement: "ads_error_import_row",
  invalid_import_columns: "ads_error_import_columns",
  invalid_import_counter: "ads_error_import_row",
  invalid_import_currency: "ads_error_import_currency",
  invalid_import_interval: "ads_error_import_row",
  invalid_import_mapping: "ads_error_import_columns",
  invalid_import_request: "ads_error_import_columns",
  invalid_import_row: "ads_error_import_row",
  invalid_import_state: "ads_error_import_state",
  invalid_import_timestamp: "ads_error_import_timestamp",
  invalid_import_timezone: "ads_error_import_timezone",
  missing_import_columns: "ads_error_import_columns",
  missing_import_currency: "ads_error_import_currency",
  missing_import_interval_end: "ads_error_import_interval_end",
  personal_activation_code_not_allowed: "ads_error_personal_code",
};

const RAW_ERROR_CODE = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$/;

/** A failed advertising request in the admin's language, never a bare server code. */
export function adErrorMessage(value: unknown, at: Translate): string {
  const code = adError(value);
  const key = AD_ERROR_KEYS[code];
  const reason = key ? at(key) : code ? adminErrorMessage(value, at, "") : "";
  return reason && !RAW_ERROR_CODE.test(reason)
    ? at("ads_action_failed", { reason })
    : at("ads_action_failed_generic", {}, "Action failed. Check the data and try again.");
}

export function countAdReportFilters(filters: AdReportFilters): number {
  return Object.entries(NO_AD_REPORT_FILTERS).filter(
    ([key, value]) => filters[key as keyof AdReportFilters] !== value
  ).length;
}

/** Advance a `YYYY-MM-DD` UTC calendar day by one day for half-open `[start, end)` bounds. */
export function addOneUtcDay(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return value;
  const next = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]) + 1));
  return next.toISOString().slice(0, 10);
}

/** Query parameters shared by the campaign report and its CSV export. */
export function adReportQuery(filters: AdReportFilters): URLSearchParams {
  const query = new URLSearchParams({ period_mode: filters.periodMode });
  if (filters.link) query.set("link_id", filters.link);
  if (filters.evidence) query.set("evidence", filters.evidence);
  if (filters.channel) query.set("channel", filters.channel);
  if (filters.currency) query.set("currency", filters.currency.toUpperCase());
  if (filters.start) query.set("start", `${filters.start}T00:00:00Z`);
  if (filters.end) query.set("end", `${addOneUtcDay(filters.end)}T00:00:00Z`);
  return query;
}
