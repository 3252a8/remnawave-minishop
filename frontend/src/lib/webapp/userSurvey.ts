import { unwrap, type ApiClient, type GetResponse } from "./publicApi";
import type { Translate } from "./types";
import { withRoutePrefix } from "./routes";
import { rewardTerms } from "./rewardPresentation";

export type UserSurvey = Extract<GetResponse<"/api/surveys">, { ok: true }>["surveys"][number];
type SurveyReward = Pick<
  UserSurvey,
  "mode" | "days" | "regular_gb" | "premium_gb" | "amount_minor" | "currency"
>;
export function surveyLink(routePrefix: string, id: number): string {
  const url = new URL(window.location.href);
  url.pathname = withRoutePrefix("/home/surveys", routePrefix);
  url.searchParams.set("survey", String(id));
  url.hash = "";
  return url.pathname + url.search;
}

export function surveyReward(item: SurveyReward, t: Translate, language: string): string {
  if (item.mode === "none") return "";
  const benefit = rewardTerms(item, t, language)
    .map(({ text }) => text)
    .join(" · ");
  if (!benefit) return "";
  return t(item.mode === "promo" ? "wa_survey_reward_promo" : "wa_survey_reward", { benefit });
}

export function completedSurveyReward(item: UserSurvey, t: Translate, language: string) {
  const terms = rewardTerms(item, t, language)
    .map(({ text }) => text)
    .join(" · ");
  if (!terms || item.mode === "none") return null;
  if (item.promo_code)
    return { text: t("wa_survey_promo_issued_with_terms", { terms }), variant: "success" } as const;
  if (item.reward_status === "applied") return { text: terms, variant: "success" } as const;
  if (item.reward_status === "pending")
    return { text: t("wa_survey_reward_pending_terms", { terms }), variant: "warning" } as const;
  if (item.reward_status === "failed")
    return { text: t("wa_survey_reward_failed_terms", { terms }), variant: "warning" } as const;
  return null;
}

export function isSurveyClosed(error: unknown): boolean {
  return (
    !!error && typeof error === "object" && "error" in error && error.error === "survey_closed"
  );
}

export async function answerSurvey(
  api: ApiClient["api"],
  item: UserSurvey,
  choice: number
): Promise<UserSurvey> {
  const receipt = unwrap(
    await api("/surveys/vote", {
      method: "POST",
      body: JSON.stringify({
        survey_id: item.id,
        step: item.progress?.length ?? 0,
        choice,
      }),
    })
  );
  return {
    ...item,
    amount_minor: receipt.completed ? (receipt.amount_minor ?? 0) : item.amount_minor,
    currency: receipt.completed ? (receipt.currency ?? "") : item.currency,
    progress: receipt.progress,
    choice: receipt.completed ? receipt.progress[0] : null,
    promo_code: receipt.promo_code,
    reward_status: receipt.reward_status,
  };
}
