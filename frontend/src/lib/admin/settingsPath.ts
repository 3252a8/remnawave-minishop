/** An address inside the Settings page: `/admin/settings/<screen>/<tab or card>`. */
export type SettingsPath = string[];

const PAYMENT_SUBSECTION_ALIASES = new Map<string, [string, string]>([
  ["cryptomus-recurring", ["cryptomus", "subscription"]],
  ["cispay-card-recurring", ["cispay", "subscription-card"]],
  ["cispay-sbp-recurring", ["cispay", "subscription-sbp"]],
]);

export function normalizeSettingsPath(path: unknown): SettingsPath {
  const parts = Array.isArray(path) ? path : String(path || "").split("/");
  const normalized = parts
    .map((part) => String(part || "").trim())
    .filter(Boolean)
    .slice(0, 3);
  if (settingsPathToken(normalized[0]) === "payments") {
    const alias = PAYMENT_SUBSECTION_ALIASES.get(settingsPathToken(normalized[1]));
    if (alias) return [normalized[0], ...alias];
  }
  return normalized;
}

export function settingsPathKey(path: unknown): string {
  return normalizeSettingsPath(path)
    .map((part) => settingsPathToken(part))
    .join("/");
}

export function settingsPathToken(value: unknown): string {
  return String(value || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[_\s]+/g, "-")
    .replace(/[^a-z0-9-]+/g, "")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

export function compactSettingsPathToken(value: unknown): string {
  return settingsPathToken(value).replace(/-/g, "");
}

export function settingsPathMatches(segment: unknown, value: unknown): boolean {
  const segmentToken = settingsPathToken(segment);
  const valueToken = settingsPathToken(value);
  if (!segmentToken || !valueToken) return false;
  return (
    segmentToken === valueToken ||
    compactSettingsPathToken(segment) === compactSettingsPathToken(value)
  );
}
