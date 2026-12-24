import { describe, expect, it, vi } from "vitest";

import { createAppActionRuntime, type AppActionRuntimeDeps } from "./appActionRuntime.js";
import { resetShellState, shellState } from "./shellState.svelte.js";

function createDeps(overrides: Partial<AppActionRuntimeDeps> = {}) {
  const state = {
    adminActiveSection: "stats",
    appSettings: {},
    autoRenewBusy: false,
    canUseInstallGuides: false,
    devicesEnabled: true,
    emailAuthEnabled: true,
    isAdmin: true,
    methods: [{ id: "card" }],
    plans: [{ id: "basic" }],
    publicInstallSubscription: null as Record<string, unknown> | null,
    screen: "home",
    selectedPlan: null as Record<string, unknown> | null,
    selectedTariffPlans: [{ id: "selected" }],
    singleTariffMode: false,
    subscription: { active: true, connect_url: "https://connect.example" },
    suggestedPromoCode: "PERSONAL20",
    supportEnabled: true,
    tariffCatalog: [{ key: "base" }],
    tariffMode: false,
    telegram: null as { openTelegramLink?: (url: string) => void } | null,
    telegramNotificationsStartLink: "https://t.me/example_bot",
    trialActivationResult: null as Record<string, unknown> | null,
    trafficMode: false,
  };
  resetShellState({
    adminActiveSection: state.adminActiveSection,
    autoRenewBusy: state.autoRenewBusy,
    publicInstallSubscription: state.publicInstallSubscription,
    screen: state.screen,
    tg: state.telegram,
  });
  const billingStore = {
    backToTariffList: vi.fn(),
    closeDeviceTopupModal: vi.fn(),
    closePaymentModal: vi.fn(),
    continueWithSelectedTariff: vi.fn(),
    openDeviceTopupModal: vi.fn(),
    openPaymentModal: vi.fn(),
    openTariffChangeModal: vi.fn(),
    openTopupModal: vi.fn(),
    selectTariff: vi.fn(),
  };
  const installGuidesStore = {
    hydrate: vi.fn((_path: string, payload: Record<string, unknown>) => payload),
    load: vi.fn(),
    loadPublic: vi.fn(async () => ({ subscription: { connect_url: "https://public.example" } })),
    publicPath: vi.fn((shareToken: string) => `/subscription-guides/public/${shareToken}`),
  };
  const calls = {
    openExternalLink: vi.fn(),
    showToast: vi.fn(),
    syncAppSectionPath: vi.fn(),
  };
  const deps = {
    accountStore: {
      continueTelegramLinkPendingAction: vi.fn(),
      linkTelegramAndActivateTrial: vi.fn(),
      linkTelegramAndClaimReferralWelcome: vi.fn(),
      openLinkEmailDialog: vi.fn(),
      openSetPasswordDialog: vi.fn(),
    },
    actionsStore: {
      trialCaptcha: { ensure: vi.fn(async () => true) },
      activateTrial: vi.fn(),
      applyPromo: vi.fn(),
      clearPromoFieldError: vi.fn(),
      setPromoCode: vi.fn(),
    },
    adminRuntime: {
      cancelAdminAssetsPrefetch: vi.fn(),
      ensureAdminBundle: vi.fn(async () => undefined),
      ensureI18nScope: vi.fn(async () => undefined),
    },
    authStore: {
      finalizeTelegramAuth: vi.fn(),
      openTelegramLogin: vi.fn(),
    },
    billing: {
      postAutoRenew: vi.fn(),
    },
    billingStore,
    canUseInstallGuides: () => state.canUseInstallGuides,
    clearLanguageClickGuard: vi.fn(),
    demoEmail: () => "demo@example.com",
    devicesStore: {
      disconnectDevice: vi.fn(),
      loadDevices: vi.fn(),
    },
    externalLinkActions: {
      openAppLaunchTarget: vi.fn(),
      openAppLink: vi.fn(),
      openExternalLink: calls.openExternalLink,
      refreshAppLaunchTarget: vi.fn(),
    },
    getAppSettings: () => state.appSettings,
    getDevicesEnabled: () => state.devicesEnabled,
    getDemoTelegramAuthPayload: () => ({ id: 1 }),
    getEmailAuthEnabled: () => state.emailAuthEnabled,
    getIsAdmin: () => state.isAdmin,
    getIsFileProtocol: () => false,
    getMethods: () => state.methods,
    getOrigin: () => "https://shop.example",
    getPartnerProgramEnabled: () => true,
    getReferralProgramEnabled: () => true,
    getPlans: () => state.plans,
    getPreloadHost: () => null,
    getRoutePathname: () => "/app/admin/stats",
    getSelectedPlan: () => state.selectedPlan,
    getSelectedTariffPlans: () => state.selectedTariffPlans,
    getSingleTariffMode: () => state.singleTariffMode,
    getSubscription: () => state.subscription,
    getSuggestedPromoCode: () => state.suggestedPromoCode,
    getSupportEnabled: () => state.supportEnabled,
    getTariffCatalog: () => state.tariffCatalog,
    getTariffMode: () => state.tariffMode,
    getTelegramNotificationsStartLink: () => state.telegramNotificationsStartLink,
    getTelegramOAuthClientId: () => 42,
    getTrafficMode: () => state.trafficMode,
    getTrialActivationResult: () => state.trialActivationResult,
    installGuidesStore,
    loadData: vi.fn(async () => undefined),
    refreshTelegram: vi.fn(() => state.telegram),
    routePrefix: "",
    showToast: calls.showToast,
    supportStore: {
      loadList: vi.fn(),
      startPolling: vi.fn(),
    },
    syncAppSectionPath: calls.syncAppSectionPath,
    t: (key: string, _params?: Record<string, unknown>, fallback?: string) => fallback || key,
    ...overrides,
  } as AppActionRuntimeDeps;
  return { billingStore, calls, deps, installGuidesStore, state };
}

describe("appActionRuntime", () => {
  it("refreshes eligibility with the devices section and still loads devices if the profile fails", async () => {
    const { deps } = createDeps();
    const runtime = createAppActionRuntime(deps);
    await runtime.loadDevices(true);
    expect(deps.loadData).toHaveBeenCalledWith({ fresh: true, preserveView: true });
    expect(deps.devicesStore.loadDevices).not.toHaveBeenCalled();

    vi.mocked(deps.loadData).mockRejectedValueOnce(new Error("offline"));
    await runtime.loadDevices(true);
    expect(deps.showToast).toHaveBeenCalledWith("wa_devices_subscription_refresh_failed");
    expect(deps.devicesStore.loadDevices).toHaveBeenCalledWith(true, true);
  });

  it("keeps billing modal inputs live through getters", () => {
    const { billingStore, deps, state } = createDeps();
    const runtime = createAppActionRuntime(deps);

    state.methods = [{ id: "crypto" }];
    state.plans = [{ id: "pro" }];
    state.singleTariffMode = true;
    state.tariffCatalog = [{ key: "premium" }];
    state.tariffMode = true;
    runtime.openPaymentModal();

    expect(billingStore.openPaymentModal).toHaveBeenCalledWith(
      true,
      true,
      state.tariffCatalog,
      state.subscription,
      state.plans,
      "crypto",
      { suggestedPromoCode: "PERSONAL20" }
    );
  });

  it("switches install actions between guides and connect links", () => {
    const { billingStore, calls, deps, installGuidesStore, state } = createDeps();
    const runtime = createAppActionRuntime(deps);

    state.canUseInstallGuides = true;
    runtime.openInstallOrConnect();

    expect(shellState.screen).toBe("install");
    expect(installGuidesStore.load).toHaveBeenCalled();
    expect(calls.openExternalLink).not.toHaveBeenCalled();

    state.canUseInstallGuides = false;
    runtime.openInstallOrConnect();

    expect(billingStore.closePaymentModal).toHaveBeenCalled();
    expect(calls.openExternalLink).toHaveBeenCalledWith("https://connect.example");
  });

  it("opens the admin panel through i18n and bundle loading", async () => {
    const { calls, deps } = createDeps();
    const runtime = createAppActionRuntime(deps);

    await runtime.openAdminPanel();

    expect(deps.adminRuntime.cancelAdminAssetsPrefetch).toHaveBeenCalled();
    expect(deps.adminRuntime.ensureI18nScope).toHaveBeenCalledWith("admin");
    expect(deps.adminRuntime.ensureAdminBundle).toHaveBeenCalled();
    expect(calls.syncAppSectionPath).toHaveBeenCalledWith("admin", false, "stats");
  });

  it("opens Telegram notification links through Telegram when available", () => {
    const { calls, deps } = createDeps();
    const openTelegramLink = vi.fn();
    shellState.tg = { openTelegramLink };
    const runtime = createAppActionRuntime(deps);

    runtime.openTelegramNotificationsBot();

    expect(shellState.telegramNotificationsBotOpenedAt).toBeGreaterThan(0);
    expect(openTelegramLink).toHaveBeenCalledWith("https://t.me/example_bot");
    expect(calls.openExternalLink).not.toHaveBeenCalled();
  });
});
