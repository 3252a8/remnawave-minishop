import { describe, expect, it, vi } from "vitest";

import {
  shouldRequestPanelSquads,
  shouldRequestUserLogs,
} from "../../../admin/sections/UserDetailPage.svelte";
import { createUsersStore } from "./usersStore.js";

const serverError = (status: number) =>
  Object.assign(new Error("service_unavailable"), { status, payload: {} });

const makeStore = (api = vi.fn()) => {
  const onToast = vi.fn();
  const store = createUsersStore({ api, onToast, at: (k, _p = {}, fb = k) => fb });
  return { store, onToast };
};

const detail = (userId: number, extra: Record<string, unknown> = {}) =>
  ({
    ok: true,
    user: { user_id: userId },
    active_subscription: null,
    subscriptions: [],
    ...extra,
  }) as never;

const makePrefs = (m: boolean, sysTg: boolean) => ({
  marketing_email: m,
  marketing_telegram: m,
  system_email: true,
  system_telegram: sysTg,
});

describe("usersStore actions error handling, busy guards, and cross-user races", () => {
  it("keeps reissue modal open on 503/failure, guards busy, and closes on success", async () => {
    const api = vi
      .fn()
      .mockRejectedValueOnce(serverError(503))
      .mockResolvedValueOnce({ ok: false, error: "subscription_reissue_failed" })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce(detail(1));
    const { store, onToast } = makeStore(api);
    store.updateState({ openedUser: { user_id: 1 }, userSubscriptionReissueOpen: true });

    await store.reissueSubscriptionUser();
    expect(onToast).toHaveBeenCalledWith("The service is unavailable. Try again later.");
    expect(store).toMatchObject({ userActionBusy: false, userSubscriptionReissueOpen: true });
    await store.reissueSubscriptionUser();
    expect(store.userSubscriptionReissueOpen).toBe(true);
    store.updateState({ userActionBusy: true });
    await store.reissueSubscriptionUser();
    expect(api).toHaveBeenCalledTimes(2);
    store.updateState({ userActionBusy: false });
    await store.reissueSubscriptionUser();
    expect(store).toMatchObject({ userActionBusy: false, userSubscriptionReissueOpen: false });
  });

  it("handles 502/503 and ignores stale cross-user responses in squad overrides", async () => {
    let resolveUser1!: (value: Record<string, unknown>) => void;
    const api = vi
      .fn()
      .mockRejectedValueOnce(serverError(502))
      .mockRejectedValueOnce(serverError(503))
      .mockReturnValueOnce(new Promise((resolve) => (resolveUser1 = resolve)));
    const { store, onToast } = makeStore(api);
    store.updateState({ openedUser: { user_id: 1 }, userSquadOverrideDraft: "sq-1" });

    await store.addUserInternalSquadOverride();
    await store.refreshUserSquadOverrides();
    expect(onToast).toHaveBeenCalledTimes(2);
    expect(store.userActionBusy).toBe(false);
    store.updateState({ userActionBusy: true });
    await store.refreshUserSquadOverrides();
    expect(api).toHaveBeenCalledTimes(2);
    store.updateState({ userActionBusy: false });
    const req = store.refreshUserSquadOverrides();
    const user2Overrides = { internal: [{ uuid: "sq-2" }], external: { mode: "inherit" } };
    store.updateState({
      openedUser: { user_id: 2 },
      openedUserDetail: detail(2, { panel_squad_overrides: user2Overrides }),
      userExternalSquadModeDraft: "inherit",
    });
    resolveUser1({
      ok: true,
      panel_squad_overrides: { internal: [{ uuid: "sq-1" }], external: { mode: "cleared" } },
    });
    await req;

    expect(store.openedUserDetail?.panel_squad_overrides).toEqual(user2Overrides);
    expect(store).toMatchObject({ userExternalSquadModeDraft: "inherit", userActionBusy: false });
  });

  it("handles 502/503 and ignores stale cross-user responses in notification prefs", async () => {
    let resolveUser1!: (value: Record<string, unknown>) => void;
    const api = vi
      .fn()
      .mockRejectedValueOnce(serverError(502))
      .mockRejectedValueOnce(serverError(503))
      .mockReturnValueOnce(new Promise((resolve) => (resolveUser1 = resolve)));
    const { store, onToast } = makeStore(api);
    const prefs1 = makePrefs(false, true);
    const prefs2 = makePrefs(true, false);
    store.updateState({ openedUser: { user_id: 1 } });

    await store.updateUserNotificationPreferences(prefs1);
    expect(onToast).toHaveBeenCalledWith("The service is unavailable. Try again later.");
    expect(await store.updateReferralRewardChoice("balance")).toBe(false);
    expect(store.userActionBusy).toBe(false);

    const req = store.updateUserNotificationPreferences(prefs1);
    store.updateState({
      openedUser: { user_id: 2 },
      openedUserDetail: detail(2, { notification_preferences: prefs2 }),
    });
    resolveUser1({ ok: true, notification_preferences: prefs1 });
    await req;

    expect(store.openedUserDetail?.notification_preferences).toEqual(prefs2);
    expect(store.userActionBusy).toBe(false);
  });
});

describe("UserDetailPage load loop guards", () => {
  it("blocks repeated panel squad and user log requests after empty or failed loads", () => {
    const squads = { hasOpenedUser: true, loadRequested: false, loading: false, squadsCount: 0 };
    expect(shouldRequestPanelSquads(squads)).toBe(true);
    expect(shouldRequestPanelSquads({ ...squads, loadRequested: true })).toBe(false);

    const logs = { openedUserId: 10, userDetailTab: "logs", loading: false, loaded: false };
    expect(shouldRequestUserLogs({ ...logs, requestedForUserId: null })).toBe(true);
    expect(shouldRequestUserLogs({ ...logs, requestedForUserId: 10 })).toBe(false);
    expect(shouldRequestUserLogs({ ...logs, openedUserId: 20, requestedForUserId: 10 })).toBe(true);
  });
});
