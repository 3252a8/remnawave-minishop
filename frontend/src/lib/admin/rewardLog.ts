import type { components } from "../api/openapi.generated";
import { fmtQuantity } from "./format";
import { fmtMinorMoney } from "./money";
import { atPlural } from "./plural";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
export type LogReward = components["schemas"]["LogRewardOut"];
/** A journal row from either the activity log or a user card, typed loosely by its consumers. */
type JournalLine = Readonly<Record<string, unknown>> & { content?: unknown; reward?: unknown };

const GIB = 1024 ** 3;

/**
 * A granted reward in the admin's language, part by part:
 * "#1 · Friend invited · 3 days · permanent traffic 5 GB · premium traffic 2 GB · 150.00 ₽".
 * An unknown source (a plugin's own) keeps its raw name instead of a blank.
 */
export function rewardLogText(reward: LogReward, at: Translate): string {
  const mode = reward.permanent ? "permanent" : "carry";
  const gigabytes = (bytes: number) => ({ amount: fmtQuantity(bytes / GIB) });
  const parts = [
    `#${reward.grant_id}`,
    at(`reward_log_source_${reward.source}`, {}, reward.source),
  ];
  if (reward.days > 0) parts.push(atPlural(at, "reward_log_days", reward.days));
  if (reward.regular_bytes > 0)
    parts.push(at(`reward_log_regular_${mode}`, gigabytes(reward.regular_bytes)));
  // One mode covers both traffic kinds of a grant, so it is named once, on the first of them.
  if (reward.premium_bytes > 0)
    parts.push(
      at(
        reward.regular_bytes > 0 ? "reward_log_premium" : `reward_log_premium_${mode}`,
        gigabytes(reward.premium_bytes)
      )
    );
  if (reward.amount_minor > 0) parts.push(fmtMinorMoney(reward.amount_minor, reward.currency));
  return parts.join(" · ");
}

/** The journal's content cell: reward terms when the API sent them, otherwise the stored text. */
export function journalContentText(entry: JournalLine, at: Translate): string {
  return isLogReward(entry.reward) ? rewardLogText(entry.reward, at) : String(entry.content || "");
}

function isLogReward(value: unknown): value is LogReward {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as LogReward).grant_id === "number" &&
    typeof (value as LogReward).source === "string"
  );
}
