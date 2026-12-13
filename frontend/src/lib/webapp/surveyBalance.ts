import type { ApiClient } from "./publicApi";
import { shellState } from "./shellState.svelte";
import type { UserSurvey } from "./userSurvey";

let requested = 0;

export async function refreshSurveyBalance(
  api: ApiClient["api"],
  survey: UserSurvey
): Promise<void> {
  if (
    survey.choice == null ||
    survey.mode !== "instant" ||
    !survey.amount_minor ||
    !shellState.data
  )
    return;
  const user = shellState.data.user;
  const request = ++requested;
  try {
    const wallet = await api("/balance");
    if (wallet.ok && request === requested && shellState.data && shellState.data.user === user)
      shellState.data = { ...shellState.data, balance: wallet };
  } catch {
    // The vote is already recorded. Keep the last known balance if the wallet is unavailable.
  }
}
