import { describe, expect, it, vi } from "vitest";

import { formatTemplate } from "../../webapp/formatters.js";
import { createUsersStore } from "./usersStore.js";
import { KEEP_TRIAL_KEY, copyText } from "./usersStoreHelpers.js";

function makeStore(api = vi.fn()) {
  return createUsersStore({
    api,
    onToast: vi.fn(),
    at: (key, _params = {}, fallback = key) => fallback,
  });
}

describe("usersStore", () => {
  it("reports whether the shared clipboard path copied a user value", async () => {
    const onToast = vi.fn();
    const copy = vi.fn().mockResolvedValueOnce(true).mockResolvedValueOnce(false);

    await copyText("alice@example.test", "Copied", onToast, copy);
    await copyText("@alice", "Copied", onToast, copy);

    expect(copy).toHaveBeenNthCalledWith(1, "alice@example.test");
    expect(copy).toHaveBeenNthCalledWith(2, "@alice");
    expect(onToast).toHaveBeenNthCalledWith(1, "Copied");
    expect(onToast).toHaveBeenNthCalledWith(2, "@alice");
  });

  it("loads users with page, filter and sorting parameters", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true, users: [{ user_id: 42 }], total: 1 });
    const store = makeStore(api);

    store.updateState({
      usersPage: 1,
      usersQuery: " ivan ",
      usersFilter: "active",
      usersPanelStatus: "enabled",
      usersPremiumTraffic: "with",
      usersTariffFilter: "tariff:Family+Annual",
      usersSort: "created_desc",
    });

    await store.loadUsers();

    expect(api).toHaveBeenCalledWith(
      "/admin/users?page=1&page_size=25&q=ivan&filter=active&panel_status=enabled&premium_traffic=with&sort=created_desc&tariff_filter=tariff%3AFamily%2BAnnual"
    );
    expect(store).toMatchObject({
      users: [{ user_id: 42 }],
      usersTotal: 1,
      usersLoading: false,
    });
  });

  it("sends the selected plugin filters and retains the returned columns and values", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      users: [{ user_id: 42, extension_values: { "example:group": "Staff" } }],
      extension_columns: [{ id: "example:group", label: "Group" }],
      extension_filters: [
        { id: "example:group", label: "Group", options: [{ value: "staff", label: "Staff" }] },
      ],
    });
    const store = makeStore(api);
    store.updateState({
      usersExtensionFilters: { "example:group": "staff", "example:region": "west" },
    });
    await store.loadUsers();

    expect(api).toHaveBeenCalledWith(
      "/admin/users?page=0&page_size=25&extension_filter=example%3Agroup%3Dstaff&extension_filter=example%3Aregion%3Dwest"
    );
    expect(store.users[0]?.extension_values).toEqual({ "example:group": "Staff" });
    expect(store.usersExtensionColumns).toEqual([{ id: "example:group", label: "Group" }]);
    expect(store.usersExtensionFilterOptions[0]?.options).toEqual([
      { value: "staff", label: "Staff" },
    ]);
  });

  it("opens user details and derives editable subscription drafts", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      user: { user_id: 7, first_name: "Ann" },
      active_subscription: {
        tariff_key: "pro",
        premium_unlimited_override: true,
        premium_bonus_bytes: 2 * 1024 ** 3,
        regular_unlimited_override: false,
        regular_bonus_bytes: 512 * 1024 ** 2,
        hwid_device_limit: 0,
      },
    });
    const store = makeStore(api);

    await store.openUser(7, { skipPush: true });

    expect(api).toHaveBeenCalledWith("/admin/users/7");
    expect(store).toMatchObject({
      openedUser: { user_id: 7, first_name: "Ann" },
      userDetailLoading: false,
      userExtendTariffKey: "pro",
      userTariffActionKey: "pro",
      premiumUnlimitedDraft: true,
      premiumBonusGbDraft: 2,
      regularUnlimitedDraft: false,
      regularBonusGbDraft: 0.5,
      hwidUnlimitedDraft: true,
      hwidDeviceLimitDraft: "",
    });
  });

  it("closes user modal and clears nested detail state", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true, user: { user_id: 9 } });
    const store = makeStore(api);

    await store.openUser({ user_id: 9 }, { skipPush: true });
    store.updateState({ userReferralsOpen: true });
    store.closeUser({ skipPush: true });

    expect(store).toMatchObject({
      openedUser: null,
      openedUserDetail: null,
      userReferralsOpen: false,
      userLogsLoaded: false,
    });
  });

  it("sends the Telegram profile link once when the button is clicked twice", async () => {
    let finish: (value: { ok: boolean }) => void = () => {};
    const api = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)))
      .mockResolvedValue({ ok: true });
    const store = makeStore(api);
    store.updateState({ openedUser: { user_id: 42 } });

    const first = store.sendTelegramProfileLink();
    const second = store.sendTelegramProfileLink();
    finish({ ok: true });
    await Promise.all([first, second]);

    const linkCalls = api.mock.calls.filter(([path]) =>
      String(path).endsWith("/telegram-profile-link")
    );
    expect(linkCalls).toHaveLength(1);
  });

  it("sends tariff HWID reset choice when changing a user tariff", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, subscription: { tariff_key: "pro" } })
      .mockResolvedValueOnce({
        ok: true,
        user: { user_id: 42 },
        active_subscription: { tariff_key: "pro" },
      });
    const store = makeStore(api);
    store.updateState({
      openedUser: { user_id: 42 },
      userTariffActionKey: "pro",
      userApplyTariffHwidLimit: true,
    });

    await store.changeUserTariff();

    expect(api).toHaveBeenNthCalledWith(1, "/admin/users/42/tariff", {
      method: "POST",
      body: JSON.stringify({ tariff_key: "pro", apply_tariff_hwid_limit: true }),
    });
    expect(store.userApplyTariffHwidLimit).toBe(false);
  });

  it("shows a tariff failure instead of claiming success when the API request fails", async () => {
    const api = vi.fn().mockRejectedValue(
      Object.assign(new Error("service_unavailable"), {
        status: 500,
        payload: { ok: false, error: "tariff_change_failed" },
      })
    );
    const onToast = vi.fn();
    const store = createUsersStore({
      api,
      onToast,
      at: (key, _params = {}, fallback = key) =>
        key === "error_tariff_change_failed" ? "Tariff sync failed" : fallback,
    });
    store.updateState({ openedUser: { user_id: 42 }, userTariffActionKey: "pro" });

    await store.changeUserTariff();

    expect(onToast).toHaveBeenCalledWith("Tariff sync failed");
    expect(store.userActionBusy).toBe(false);
    expect(store.userTariffActionKey).toBe("pro");
  });

  it("keeps a changed tariff draft when the server reports success without changing it", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true, subscription: { tariff_key: "basic" } });
    const onToast = vi.fn();
    const store = createUsersStore({
      api,
      onToast,
      at: (key, _params = {}, fallback = key) => fallback,
    });
    store.updateState({
      openedUser: { user_id: 42 },
      userTariffActionKey: "pro",
      userTariffActionBaselineKey: "basic",
    });

    await store.changeUserTariff();

    expect(api).toHaveBeenCalledTimes(1);
    expect(onToast).toHaveBeenCalledWith(
      "Could not verify the saved tariff. Refresh the user card and try again."
    );
    expect(store.userTariffActionBaselineKey).toBe("basic");
  });

  it.each([
    { sub: { is_trial: true }, mode: "days", term: { days: 2 } },
    { sub: { status_from_panel: "TRIAL" }, mode: "days", term: { days: 2 } },
    { sub: { provider: "trial" }, mode: "date", term: { end_date: "2031-01-01" } },
  ] as const)(
    "preserves an active trial when changing its term by $mode",
    async ({ sub, mode, term }) => {
      const api = vi.fn().mockResolvedValue({
        ok: true,
        user: { user_id: 42 },
        active_subscription: sub,
      });
      const store = makeStore(api);
      await store.openUser(42, { skipPush: true });
      expect(store.userExtendTariffKey).toBe(KEEP_TRIAL_KEY);
      store.updateState({
        userExtendMode: mode,
        userExtendDays: 2,
        userExtendEndDate: "2031-01-01",
        userApplyTariffHwidLimit: true,
      });

      await store.extendUser();

      expect(api).toHaveBeenCalledWith("/admin/users/42/extend", {
        method: "POST",
        body: JSON.stringify({ extend_hwid_devices: true, ...term, keep_tariff: true }),
      });
    }
  );

  it("allows explicit assignment of a period tariff instead of keeping a trial", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      user: { user_id: 42 },
      active_subscription: { is_trial: true },
    });
    const store = makeStore(api);
    await store.openUser(42, { skipPush: true });
    store.updateState({ userExtendTariffKey: "trial", userExtendDays: 3 });
    await store.extendUser();
    expect(api).toHaveBeenCalledWith("/admin/users/42/extend", {
      method: "POST",
      body: JSON.stringify({ extend_hwid_devices: true, days: 3, tariff_key: "trial" }),
    });
  });

  it("sends signed day and exact-date subscription term changes", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, user: { user_id: 42 }, active_subscription: null })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, user: { user_id: 42 }, active_subscription: null });
    const store = makeStore(api);
    store.updateState({
      openedUser: { user_id: 42 },
      userExtendMode: "days",
      userExtendDays: -365,
    });

    await store.extendUser();

    expect(api).toHaveBeenNthCalledWith(1, "/admin/users/42/extend", {
      method: "POST",
      body: JSON.stringify({ extend_hwid_devices: true, days: -365 }),
    });

    store.updateState({ userExtendMode: "date", userExtendEndDate: "2031-01-01" });
    await store.extendUser();

    expect(api).toHaveBeenNthCalledWith(3, "/admin/users/42/extend", {
      method: "POST",
      body: JSON.stringify({ extend_hwid_devices: true, end_date: "2031-01-01" }),
    });
  });

  it("shows traffic grant toasts with interpolated user identity", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({
        ok: true,
        user: { user_id: 77, first_name: "Ann", last_name: "Lee", username: "ann" },
        active_subscription: null,
      });
    const onToast = vi.fn();
    const at = vi.fn((key, params = {}, fallback = key) =>
      formatTemplate(
        key === "traffic_grant_premium_done"
          ? "+{gb} GB premium granted to {user} (ID: {user_id})"
          : fallback,
        params
      )
    );
    const store = createUsersStore({ api, onToast, at });

    store.updateState({
      openedUser: {
        user_id: 77,
        minishop_id: "ms_" + "a".repeat(32),
        first_name: "Ann",
        last_name: "Lee",
        username: "ann",
      },
      grantTrafficGbDraft: "25",
      grantTrafficKindDraft: "premium",
    });

    await store.grantTraffic();

    expect(api).toHaveBeenNthCalledWith(1, "/admin/users/77/traffic-grant", {
      method: "POST",
      body: JSON.stringify({ kind: "premium", gb: 25 }),
    });
    expect(at).toHaveBeenCalledWith(
      "traffic_grant_premium_done",
      { gb: 25, user_id: "ms_" + "a".repeat(32), user: "Ann Lee" },
      "✅ +{gb} GB of premium traffic granted to {user} (ID: {user_id})"
    );
    expect(onToast).toHaveBeenCalledWith(
      "+25 GB premium granted to Ann Lee (ID: ms_" + "a".repeat(32) + ")"
    );
    expect(onToast.mock.calls[0][0]).not.toContain("{user_id}");
  });

  it("posts a balance adjustment and refreshes the immutable ledger", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, balance: { amount: "500.00", currency: "RUB" } })
      .mockResolvedValueOnce({
        ok: true,
        user: { user_id: 77, first_name: "Ann" },
        active_subscription: null,
        balance: { amount: "500.00", currency: "RUB", history: [{ entry_id: 1 }] },
      });
    const store = makeStore(api);
    store.updateState({ openedUser: { user_id: 77 } });

    await store.adjustUserBalance({
      target: "partner",
      mode: "add",
      amount: 500,
      reason: "Goodwill credit",
      idempotency_key: "adjust:77:1",
    });

    expect(api).toHaveBeenNthCalledWith(1, "/admin/users/77/balance-adjustment", {
      method: "POST",
      body: JSON.stringify({
        target: "partner",
        mode: "add",
        amount: 500,
        reason: "Goodwill credit",
        idempotency_key: "adjust:77:1",
      }),
    });
    expect(api).toHaveBeenNthCalledWith(2, "/admin/users/77");
    expect(store.openedUserDetail?.balance.history).toEqual([{ entry_id: 1 }]);
  });
});
