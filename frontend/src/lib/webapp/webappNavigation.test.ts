import { describe, expect, it, vi } from "vitest";

import { createWebappNavigation } from "./webappNavigation.js";
type TestOverrides = Record<string, unknown>;

function makeNavigation(overrides: TestOverrides = {}) {
  const state = {
    activeTab: "",
    screen: "",
  };
  const deps = {
    canUseInstallGuides: () => true,
    closePaymentModal: vi.fn(),
    devicesEnabled: () => true,
    loadDevices: vi.fn(),
    loadInstallGuides: vi.fn(),
    loadSupport: vi.fn(),
    openConnectLink: vi.fn(),
    partnerProgramEnabled: () => true,
    referralProgramEnabled: () => true,
    setActiveTab: vi.fn((tab) => {
      state.activeTab = tab;
    }),
    setScreen: vi.fn((screen) => {
      state.screen = screen;
    }),
    supportEnabled: () => true,
    syncSectionPath: vi.fn(),
    ...overrides,
  };
  return { deps, navigation: createWebappNavigation(deps), state };
}

describe("createWebappNavigation", () => {
  it("navigates to ordinary sections", () => {
    const { deps, navigation, state } = makeNavigation();

    expect(navigation.goInvite()).toBe(true);

    expect(deps.closePaymentModal).toHaveBeenCalledOnce();
    expect(state).toEqual({ activeTab: "invite", screen: "invite" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("invite");
  });

  it("opens the trial as a child of Home", () => {
    const { deps, navigation, state } = makeNavigation();

    expect(navigation.goTrial()).toBe(true);

    expect(state).toEqual({ activeTab: "home", screen: "trial" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("trial");
  });

  it("opens shared access next to the devices, also without their section", () => {
    const { deps, navigation, state } = makeNavigation({ devicesEnabled: () => false });

    expect(navigation.goFamily()).toBe(true);

    expect(state).toEqual({ activeTab: "devices", screen: "family" });
    expect(deps.closePaymentModal).toHaveBeenCalledOnce();
    expect(deps.syncSectionPath).toHaveBeenCalledWith("family");
    expect(deps.loadDevices).not.toHaveBeenCalled();
  });

  it("opens status as a native child of Settings by default", () => {
    const { deps, navigation, state } = makeNavigation();

    navigation.goStatus();

    expect(state).toEqual({ activeTab: "settings", screen: "status" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("status");
  });

  it("opens notification preferences as a child of Settings", () => {
    const { deps, navigation, state } = makeNavigation();

    navigation.goNotifications();

    expect(state).toEqual({ activeTab: "settings", screen: "notifications" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("notifications");
  });

  it("opens payment history as a child of Settings", () => {
    const { deps, navigation, state } = makeNavigation();
    navigation.goPaymentHistory();
    expect(state).toEqual({ activeTab: "settings", screen: "payment-history" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("payment-history");
  });

  it("keeps Home active when status is opened from the Home card", () => {
    const { navigation, state } = makeNavigation();

    navigation.goStatus("home");

    expect(state).toEqual({ activeTab: "home", screen: "status" });
  });

  it("keeps gifts and promos accessible when referrals are disabled", () => {
    const { deps, navigation, state } = makeNavigation({
      referralProgramEnabled: () => false,
    });

    expect(navigation.goInvite()).toBe(true);
    expect(state).toEqual({ activeTab: "invite", screen: "invite" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("invite");
  });

  it("opens the partner program as a child of Settings when its entry is there", () => {
    const { deps, navigation, state } = makeNavigation();

    expect(navigation.goPartner()).toBe(true);

    expect(state).toEqual({ activeTab: "settings", screen: "partner" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("partner");
  });

  it("keeps the partner program on its own navigation item when bonuses are disabled", () => {
    const { navigation, state } = makeNavigation({
      referralProgramEnabled: () => false,
    });

    expect(navigation.goPartner()).toBe(true);

    expect(state).toEqual({ activeTab: "partner", screen: "partner" });
  });

  it("guards the partner route while the live feature flag is disabled", () => {
    const { deps, navigation, state } = makeNavigation({
      partnerProgramEnabled: () => false,
    });

    expect(navigation.goPartner()).toBe(false);
    expect(state).toEqual({ activeTab: "", screen: "" });
    expect(deps.syncSectionPath).not.toHaveBeenCalled();
  });

  it("opens the connect link instead of install guides when guides are unavailable", () => {
    const { deps, navigation } = makeNavigation({ canUseInstallGuides: () => false });

    expect(navigation.goInstall()).toBe(false);

    expect(deps.openConnectLink).toHaveBeenCalledOnce();
    expect(deps.loadInstallGuides).not.toHaveBeenCalled();
    expect(deps.closePaymentModal).not.toHaveBeenCalled();
  });

  it("loads install guides after entering the install screen", () => {
    const { deps, navigation, state } = makeNavigation();

    expect(navigation.goInstall()).toBe(true);

    expect(state).toEqual({ activeTab: "home", screen: "install" });
    expect(deps.syncSectionPath).toHaveBeenCalledWith("install");
    expect(deps.loadInstallGuides).toHaveBeenCalledOnce();
  });

  it("guards unavailable devices and support sections", () => {
    const disabledDevices = makeNavigation({ devicesEnabled: () => false });
    const disabledSupport = makeNavigation({ supportEnabled: () => false });

    expect(disabledDevices.navigation.goDevices()).toBe(false);
    expect(disabledSupport.navigation.goSupport()).toBe(false);

    expect(disabledDevices.deps.loadDevices).not.toHaveBeenCalled();
    expect(disabledSupport.deps.loadSupport).not.toHaveBeenCalled();
  });

  it("runs section side effects after entering devices and support", () => {
    const { deps, navigation } = makeNavigation();

    expect(navigation.goDevices()).toBe(true);
    expect(navigation.goSupport()).toBe(true);

    expect(deps.loadDevices).toHaveBeenCalledOnce();
    expect(deps.loadSupport).toHaveBeenCalledOnce();
  });
});
