/** The period filter of admin lists: a preset or two local calendar days. */
export type PeriodPreset = "" | "today" | "7d" | "30d" | "custom";
export type PeriodFilter = {
  preset: PeriodPreset;
  /** `YYYY-MM-DD`, used by the custom preset; both days are included. */
  from: string;
  until: string;
};

const PRESET_DAYS: Partial<Record<PeriodPreset, number>> = { today: 1, "7d": 7, "30d": 30 };

function localMidnight(date: Date, shiftDays = 0): string {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + shiftDays).toISOString();
}

function parseDay(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
}

/** Bounds for the server: `start` is included, `end` is not. */
export function periodRange(
  { preset, from, until }: PeriodFilter,
  now = new Date()
): { start?: string; end?: string } {
  const days = PRESET_DAYS[preset];
  if (days) return { start: localMidnight(now, 1 - days) };
  if (preset !== "custom") return {};
  let first = parseDay(from);
  let last = parseDay(until);
  // Days picked in the wrong order still name the same period.
  if (first && last && last < first) [first, last] = [last, first];
  return {
    ...(first ? { start: localMidnight(first) } : {}),
    ...(last ? { end: localMidnight(last, 1) } : {}),
  };
}
