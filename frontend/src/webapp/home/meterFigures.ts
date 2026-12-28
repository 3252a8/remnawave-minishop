/**
 * The figures of a card of the traffic a theme arranges (HomeMeterCard): what is used, large,
 * what it is a part of, and when it starts anew.
 */
import { formatTrafficBytes } from "$lib/webapp/formatters.js";
import type { Translate } from "$lib/webapp/types.js";

/** «62» «of 150 GB»: one unit is said once, two units each keep theirs. */
export function trafficFigures(
  used: unknown,
  limit: unknown,
  t: Translate
): { value: string; of: string } {
  const all = formatTrafficBytes(Math.max(0, Number(limit || 0)));
  const spent = formatTrafficBytes(Math.max(0, Number(used || 0)));
  const unit = all.replace(/^\S+/, "");
  return {
    value: unit && spent.endsWith(unit) ? spent.slice(0, -unit.length) : spent,
    of: t("wa_home_of_limit", { limit: all }),
  };
}

/** «Starts anew on 1 January», or the shop's rule when no day is known. */
export function resetNote(date: string, rule: string, language: string, t: Translate): string {
  const day = /^(\d{2})\.(\d{2})\.(\d{4})/.exec(date);
  if (!day) return rule;
  const at = new Date(Date.UTC(+day[3], +day[2] - 1, +day[1]));
  const text = new Intl.DateTimeFormat(language, {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
  return t("wa_home_resets_on", { date: text.format(at) });
}
