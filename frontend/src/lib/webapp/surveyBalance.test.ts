import { afterEach, expect, it, vi } from "vitest";
import type { ApiClient } from "./publicApi";
import { shellState } from "./shellState.svelte";
import { refreshSurveyBalance } from "./surveyBalance";
import type { UserSurvey } from "./userSurvey";

const paid = { choice: 0, mode: "instant", amount_minor: 12550 } as UserSurvey;

afterEach(() => {
  shellState.data = null;
});

it("preserves the last balance on an unavailable wallet and ignores unfinished or non-cash rewards", async () => {
  shellState.data = { user: { id: 1 }, balance: { amount_minor: 100 } };
  const failed = vi.fn().mockRejectedValue(new Error("offline"));
  const api = failed as ApiClient["api"];
  await refreshSurveyBalance(api, { ...paid, choice: null });
  await refreshSurveyBalance(api, { ...paid, amount_minor: 0 });
  expect(failed).not.toHaveBeenCalled();
  await refreshSurveyBalance(api, paid);
  expect(failed).toHaveBeenCalledExactlyOnceWith("/balance");
  expect(shellState.data.balance).toEqual({ amount_minor: 100 });
});
