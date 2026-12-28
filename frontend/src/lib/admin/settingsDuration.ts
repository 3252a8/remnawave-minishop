import type { AdminSettingField } from "./settingsSections";

/** Settings are stored in seconds; the page shows a round number of a larger unit. */
export const DURATION_UNITS = [
  { id: "seconds", size: 1 },
  { id: "minutes", size: 60 },
  { id: "hours", size: 3600 },
  { id: "days", size: 86400 },
] as const;
export type DurationUnit = (typeof DURATION_UNITS)[number]["id"];

export function isDurationSetting(field: AdminSettingField): boolean {
  return (field.type === "int" || field.type === "float") && /_SECONDS$/.test(field.key);
}

export function durationSize(unit: DurationUnit): number {
  return DURATION_UNITS.find((item) => item.id === unit)?.size ?? 1;
}

/** The largest unit the value is a whole number of; a day alone reads better as 24 hours. */
export function durationUnitOf(value: unknown): DurationUnit {
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds <= 0) return "seconds";
  const unit = [...DURATION_UNITS]
    .reverse()
    .find(({ id, size }) => seconds % size === 0 && (id !== "days" || seconds > size));
  return unit?.id ?? "seconds";
}

export function toSeconds(amount: string | number, unit: DurationUnit): number | "" {
  const value = String(amount).trim().replace(",", ".");
  if (!value || !Number.isFinite(Number(value))) return "";
  return Math.round(Number(value) * durationSize(unit) * 1000) / 1000;
}
