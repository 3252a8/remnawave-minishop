import { activeTabForWebappSection } from "./sectionAvailability.js";
import {
  resolveInitialLoadRoute,
  resolveLoadedWebappRoute,
  resolveSupportLoadRoute,
} from "./appLoadFlow.js";
import type { ApplyPostLoadBillingDeeplinksInput } from "./billingDeeplinkEffects.js";
import { isPlansRoute } from "./deeplinks.js";
import type { LoadSectionDataInput } from "./sectionDataLoader.js";
import { createLoadPerfProbe } from "./loadPerfProbe.js";
import { shellState } from "./shellState.svelte";
import { maintenanceFailure } from "./maintenance";
import type { PlanView, SubscriptionView, WebappData, WebappRecord } from "./types";

export type AppLoadDataOptions = {
  adminSection?: string | null;
  fresh?: boolean;
  preserveView?: boolean;
  section?: string | null;
};

type AdminRuntime = {
  cancelAdminAssetsPrefetch: () => void;
  ensureAdminBundle: () => Promise<unknown>;
  ensureI18nScope: (scope: string) => Promise<unknown>;
  preloadAdminBundle: () => Promise<unknown>;
  scheduleAdminAssetsPrefetch: (adminAllowed?: boolean) => void;
};

type ModalState = {
  changeModalOpen: boolean;
  deviceTopupModalOpen: boolean;
  topupKind: string;
  topupModalOpen: boolean;
  paymentModalOpen?: boolean;
};

type AppLoadExecutorDeps = {
  adminRuntime: AdminRuntime;
  applyPostLoadBillingDeeplinks: (input: ApplyPostLoadBillingDeeplinksInput) => void;
  currentSearchParams: () => URLSearchParams;
  dataClientLoadData: (options: { fresh: boolean }) => Promise<WebappData>;
  ensureWebappLanguage: (language: string) => Promise<void>;
  getModalState: () => ModalState;
  getWindowSearch: () => string;
  hasCheckoutEntry?: () => boolean;
  hydrateSupportUnread: (input: { supportEnabled: boolean; unreadCount: unknown }) => void;
  initialAdminSectionFromLocation: () => string;
  isDocsDemo: () => boolean;
  isMock: () => boolean;
  loadDeviceTopupOptions: () => Promise<unknown>;
  loadInstallGuides: () => unknown;
  loadSectionData: (input: LoadSectionDataInput) => Promise<void>;
  loadTariffChangeOptions: () => Promise<unknown>;
  loadTopupOptions: (kind: string) => Promise<unknown>;
  rememberLanguage: (language: string) => void;
  resetBillingSelection: (defaultMethod: string) => void;
  routePathnameFromLocation: () => string;
  routePrefix: string;
  showAdminUnavailable: () => void;
  /** Starts the customer startup requests; the result assigns them to the loaded account. */
  startCustomerPrefetch?: (screen: string) => (owner: string) => void;
  syncLoadedRoute: (input: {
    initialAdminSection: string | null;
    initialSupportTicketId: number | null;
    section: string;
    supportTargetPath: string | null;
  }) => void;
};

function recordField(value: unknown): WebappRecord {
  return value && typeof value === "object" ? (value as WebappRecord) : {};
}

function arrayField(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function defaultPaymentMethodId(payload: WebappRecord): string {
  const firstMethod = recordField(arrayField(payload.payment_methods)[0]);
  return String(firstMethod.id || "");
}

function assertMaintenanceInactive(): void {
  if (shellState.mode === "maintenance") {
    throw maintenanceFailure();
  }
}

export function createAppLoadExecutor({
  adminRuntime,
  applyPostLoadBillingDeeplinks,
  currentSearchParams,
  dataClientLoadData,
  ensureWebappLanguage,
  getModalState,
  getWindowSearch,
  hasCheckoutEntry = () => false,
  hydrateSupportUnread,
  initialAdminSectionFromLocation,
  isDocsDemo,
  isMock,
  loadDeviceTopupOptions,
  loadInstallGuides,
  loadSectionData,
  loadTariffChangeOptions,
  loadTopupOptions,
  rememberLanguage,
  resetBillingSelection,
  routePathnameFromLocation,
  routePrefix,
  showAdminUnavailable,
  startCustomerPrefetch,
  syncLoadedRoute,
}: AppLoadExecutorDeps) {
  async function loadData(options: AppLoadDataOptions = {}): Promise<WebappData> {
    assertMaintenanceInactive();
    const currentQuery = currentSearchParams();
    const initialRoute = resolveInitialLoadRoute({
      activeTab: shellState.activeTab,
      adminActiveSection: shellState.adminActiveSection,
      adminSection: options.adminSection,
      fallbackAdminSection: initialAdminSectionFromLocation(),
      mock: isMock(),
      pathname: routePathnameFromLocation(),
      preserveView: options.preserveView === true,
      routePrefix,
      screen: shellState.screen,
      screenQuery: currentQuery.get("screen"),
      section: options.section,
    });
    const perfProbe = createLoadPerfProbe(currentQuery.has("perfprobe"), initialRoute.routeSection);
    const installGuidesPromise = initialRoute.shouldPreloadInstallGuides
      ? loadInstallGuides()
      : null;
    const pendingAdminPreload =
      initialRoute.routeSection === "admin"
        ? adminRuntime.preloadAdminBundle().catch(() => false)
        : null;
    // On the first load of a customer screen, the plugin list and the theme
    // JavaScript check go out together with /me instead of after it.
    const assignCustomerPrefetch =
      !shellState.data && initialRoute.routeSection !== "admin" && startCustomerPrefetch
        ? startCustomerPrefetch(initialRoute.routeSection)
        : null;
    const payload = await dataClientLoadData({ fresh: options.fresh === true });
    assertMaintenanceInactive();
    perfProbe.mark("data");
    if (!payload.ok) throw new Error(String(payload.error || "load_failed"));
    assignCustomerPrefetch?.(String(recordField(payload.user).id ?? ""));
    const userLanguage = String(recordField(payload.user).language_code || "");
    if (userLanguage) {
      try {
        await ensureWebappLanguage(userLanguage);
      } catch (_error) {
        void _error;
      }
      rememberLanguage(userLanguage);
    }
    assertMaintenanceInactive();
    shellState.data = payload;
    if (!getModalState().paymentModalOpen) {
      resetBillingSelection(defaultPaymentMethodId(payload));
    }

    // A user can switch sections while the initial request is in flight. Resolve the
    // route again from the live URL and shell state so completing that request does
    // not restore the section that was active when it started.
    const currentRoute = resolveInitialLoadRoute({
      activeTab: shellState.activeTab,
      adminActiveSection: shellState.adminActiveSection,
      adminSection: options.adminSection,
      fallbackAdminSection: initialAdminSectionFromLocation(),
      mock: isMock(),
      pathname: routePathnameFromLocation(),
      preserveView: options.preserveView === true,
      routePrefix,
      screen: shellState.screen,
      screenQuery: currentSearchParams().get("screen"),
      section: options.section,
    });
    const loadedRoute = resolveLoadedWebappRoute({
      defaultEntry:
        currentRoute.defaultEntry &&
        !hasCheckoutEntry() &&
        !currentQuery.has("topup") &&
        currentQuery.get("after_login") !== "renew" &&
        currentQuery.get("renew") !== "1",
      fallbackAdminSection: initialAdminSectionFromLocation(),
      partnerProgramPreview: currentSearchParams().has("partner_scenario"),
      payload,
      preservedAdminSection: currentRoute.preservedAdminSection,
      routeSection: currentRoute.routeSection,
    });
    let section = loadedRoute.section;
    const initialAdminSection = loadedRoute.initialAdminSection;
    if (section === "admin" && recordField(payload.user).is_admin) {
      adminRuntime.cancelAdminAssetsPrefetch();
      try {
        await Promise.all([
          pendingAdminPreload,
          adminRuntime.ensureI18nScope("admin"),
          adminRuntime.ensureAdminBundle(),
        ]);
        assertMaintenanceInactive();
        shellState.activeTab = "settings";
        shellState.adminActiveSection = initialAdminSection || "stats";
        shellState.mode = "app";
        shellState.screen = "admin";
      } catch (_error) {
        assertMaintenanceInactive();
        void _error;
        section = "settings";
        shellState.activeTab = "settings";
        shellState.mode = "app";
        shellState.screen = "settings";
        showAdminUnavailable();
      }
    }
    perfProbe.mark("admin");

    const supportRoute = resolveSupportLoadRoute({
      pathname: routePathnameFromLocation(),
      routePrefix,
      section,
    });
    const initialSupportTicketId = supportRoute.initialSupportTicketId;
    const plansRoute = isPlansRoute(routePathnameFromLocation(), routePrefix);
    if (isDocsDemo()) shellState.docsDemoParentRouteConsumed = true;
    shellState.activeTab =
      section === loadedRoute.section ? loadedRoute.activeTab : activeTabForWebappSection(section);
    shellState.mode = "app";
    shellState.screen = section;
    if (loadedRoute.shouldPrefetchAdminAssets) {
      adminRuntime.scheduleAdminAssetsPrefetch(true);
    }
    hydrateSupportUnread({
      supportEnabled: loadedRoute.supportEnabled,
      unreadCount: payload.support_unread_count,
    });
    syncLoadedRoute({
      initialAdminSection,
      initialSupportTicketId,
      section,
      supportTargetPath: supportRoute.targetPath,
    });
    await loadSectionData({
      initialSupportTicketId,
      installGuidesPromise,
      payload,
      section,
    });
    assertMaintenanceInactive();
    perfProbe.mark("section");

    const modalState = getModalState();
    if (modalState.topupModalOpen) {
      await loadTopupOptions(modalState.topupKind);
      assertMaintenanceInactive();
    }
    if (modalState.deviceTopupModalOpen) {
      await loadDeviceTopupOptions();
      assertMaintenanceInactive();
    }
    if (modalState.changeModalOpen) {
      await loadTariffChangeOptions();
      assertMaintenanceInactive();
    }

    applyPostLoadBillingDeeplinks({
      defaultMethod: defaultPaymentMethodId(payload),
      plans: arrayField(payload.plans) as PlanView[],
      ...(plansRoute ? { plansRoute: true } : {}),
      search: getWindowSearch(),
      subscription: recordField(payload.subscription) as SubscriptionView,
    });
    perfProbe.finish(section);
    return payload;
  }

  return {
    loadData,
  };
}
