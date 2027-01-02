<script lang="ts">
  import { setTrafficUnitLabel } from "$lib/webapp/trafficUnit.svelte";
  import { onMount, tick, untrack } from "svelte";
  import { cameForArrival } from "./lib/webapp/arrival.svelte";
  import { startCheckoutTemplate } from "./webapp/checkout/checkoutTemplate.svelte.js";
  import CheckoutWaiting from "./webapp/checkout/CheckoutWaiting.svelte";
  import { createShellTheme } from "./webapp/shellTheme.svelte";
  import ShellThemeSheets from "./webapp/ShellThemeSheets.svelte";
  import { provideBannerMedia } from "./lib/webapp/bannerAppearance";
  import { captureAdvertising } from "./lib/webapp/advertising";
  import { Toaster, toast as sonnerToast } from "svelte-sonner";
  import { TOAST_OFFSET, toastPositionOf } from "$lib/webapp/toastPlace";
  import { Tooltip } from "$components/ui/primitives.js";

  import AppModeContent from "./webapp/AppModeContent.svelte";
  import ThemeEffectsHost from "./webapp/ThemeEffectsHost.svelte";

  import {
    MANUAL_LOGOUT_FLAG_KEY,
    TELEGRAM_MINI_APP_AUTH_TIMEOUT_MS,
    TELEGRAM_SDK_ACTION_TIMEOUT_MS,
    TELEGRAM_SDK_BOOT_TIMEOUT_MS,
    TELEGRAM_WEBAPP_SCRIPT_URL,
  } from "./lib/webapp/constants";

  import {
    applyFavicon,
    applyDocumentTitle,
    readJsonScript,
    structuredCloneSafe,
  } from "./lib/webapp/browser.js";
  import { isExternalAppLaunchPath, readExternalAppLaunchTarget } from "./lib/webapp/appLinks.js";
  import { canUseSubscriptionInstallGuides } from "./lib/webapp/connectLinks.js";
  import { themeEffectsEnabled, themeEffectsIdentity } from "./lib/webapp/themeEffectsViewer";
  import { createI18n } from "./lib/webapp/i18n.js";
  import {
    currentSearchParams,
    hasEmailCodeLoginDeeplink,
    readCheckoutDeeplink,
    readCheckoutPromoDeeplink,
    readRenewalDeeplink,
    stripCheckoutPromoQueryFromUrl,
    stripCheckoutDeeplinkFromUrl,
    stripRenewalLoginQueryFromUrl,
    stripTopupQueryFromUrl,
  } from "./lib/webapp/deeplinks";
  import { createDocsDemoRouter } from "./lib/webapp/docsDemoRoutes.js";
  import { restoreCheckoutMergeDestination } from "./lib/webapp/checkoutMergeDestination";
  import { readThemePreviewDraft } from "./lib/webapp/themeStyle";
  import { computeAppShellView, type AppShellView } from "./lib/webapp/appShellView.js";
  import type { AppActionRuntime } from "./lib/webapp/appActionRuntime.js";
  import { createExternalLinkRuntime } from "./lib/webapp/externalLinkRuntime.js";
  import { createAppLoadExecutor, type AppLoadDataOptions } from "./lib/webapp/appLoadExecutor.js";
  import { createPopstateLifecycle } from "./lib/webapp/popstateLifecycle.js";
  import { miniAppLaunchPath } from "./lib/webapp/miniAppStartRoute.js";
  import { isPlansRoute } from "./lib/webapp/deeplinks.js";
  import { PLANS_PATH, supportTicketIdFromPath, withRoutePrefix } from "./lib/webapp/routes.js";
  import { readTelegramMiniAppInitDataFromLocation as readInitialTelegramData } from "./lib/webapp/telegramSdk.js";
  import {
    buildAppAdminPanelProps,
    createAppFactories,
    createShellAppActions,
  } from "./lib/webapp/appFactories";
  import {
    closeDisabledEmailAuthDialogs,
    syncShellBillingSelection,
    syncShellEmailAvatar,
  } from "./lib/webapp/shellEffects.js";
  import {
    normalizeThemePreference,
    THEME_PREFERENCE_DEFAULT,
  } from "./lib/webapp/themePreference.js";
  import {
    builderPreviewKind,
    createBuilderPreview,
    previewCustomer,
    previewing,
    withPreviewLogin,
  } from "./lib/webapp/builderPreview.svelte";
  import { followShopLogo, shopLogo } from "./lib/webapp/shopLogo.svelte";
  import { watchAppearanceTime } from "./lib/webapp/appearanceSignals.svelte";
  import { startCustomerStartupPrefetch } from "./lib/webapp/startupPrefetch.js";
  import {
    loadThemePreference,
    readLocalThemePreference,
    rememberRenderedThemeScheme,
    saveThemePreference,
  } from "./lib/webapp/themePreferenceStorage.js";
  import {
    systemColorSchemeFromMedia,
    telegramColorScheme,
    watchMediaColorScheme,
    watchTelegramColorScheme,
  } from "./lib/webapp/telegramChrome.js";

  /** Used-traffic percent from which top-up modals and CTAs unlock in the web app home screen */
  const TRAFFIC_TOPUP_UNLOCK_PERCENT = 80;
  const TELEGRAM_NOTIFICATIONS_RESUME_REFRESH_COOLDOWN_MS = 1500;
  import { CSRF_COOKIE_NAME, readCookie } from "./lib/webapp/session.js";
  import { createTelegramRuntime, type TelegramWebApp } from "./lib/webapp/telegramRuntime.js";
  import { resetShellState, shellState } from "./lib/webapp/shellState.svelte";
  import type { ThemeEffectState } from "./lib/webapp/themeEffectsSdk";
  import {
    FALLBACK_WEBAPP_CONFIG,
    asWebappRecord,
    asWebappRecordOrNull,
    type AdminPanelProps,
    type PlanView,
    type SubscriptionView,
    type UserProfile,
    type WebappConfig,
    type WebappData,
    type WebappMockRuntime,
    type WebappMockSource,
    type WebappRecord,
  } from "./lib/webapp/types.js";

  let { mockRuntime = null }: { mockRuntime?: WebappMockRuntime | null } = $props();

  function initialMockRuntime(): WebappMockRuntime | null {
    return mockRuntime;
  }

  const stableMockRuntime = initialMockRuntime();

  const FALLBACK_BRAND_TITLE = "/minishop";
  const EMPTY_MOCK: WebappMockSource = {
    config: {
      ...FALLBACK_WEBAPP_CONFIG,
      title: FALLBACK_BRAND_TITLE,
    },
    data: {
      plans: [],
      payment_methods: [],
      subscription: {},
      settings: {},
      referral: {},
      themes_catalog: { default_theme: "dark", themes: [] },
    },
  };
  const MOCK_SOURCE: WebappMockSource = stableMockRuntime?.source || EMPTY_MOCK;
  const MOCK_DATA = MOCK_SOURCE.data || {};
  const runtimeMockApi = stableMockRuntime?.mockApi || null;
  const previewBoardComponent = stableMockRuntime?.PreviewBoard || null;
  const isDocsDemo = stableMockRuntime?.docsDemo === true;
  const routePrefix = isDocsDemo ? "/demo/runtime" : "";
  restoreCheckoutMergeDestination(routePrefix);
  const query = new URLSearchParams(window.location.search);
  const miniAppStartPath = miniAppLaunchPath(
    window.location.search,
    window.location.hash,
    readInitialTelegramData(),
    window.Telegram?.WebApp?.initDataUnsafe?.start_param
  );
  const initialCheckoutDeeplink = readCheckoutDeeplink();
  // Checkout has no screen of its own, so the boot sync moves the URL to home
  // before the data load finishes. Remember the intent while it is still
  // readable; the modal opens once plans and the subscription are known.
  const plansRouteRequested =
    miniAppStartPath === PLANS_PATH || isPlansRoute(window.location.pathname, routePrefix);
  if (miniAppStartPath) {
    const target = withRoutePrefix(miniAppStartPath, routePrefix);
    if (window.location.pathname !== target) {
      window.history.replaceState(
        window.history.state,
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
  }
  const isAppLaunchRoute = isExternalAppLaunchPath(window.location.pathname);
  stableMockRuntime?.applyPreviewMock?.(query.get("mock"));
  const isPreviewBoard = Boolean(previewBoardComponent) && query.get("preview") === "all";
  const injectedConfig = asWebappRecordOrNull(readJsonScript("webapp-config"));
  const injectedI18n = asWebappRecordOrNull(readJsonScript("i18n"));
  const isLocalShell =
    window.location.protocol === "file:" ||
    ["", "localhost", "127.0.0.1"].includes(window.location.hostname);
  const MOCK: WebappMockSource | null =
    stableMockRuntime?.mockApi && !injectedConfig && (isLocalShell || isDocsDemo)
      ? MOCK_SOURCE
      : null;
  const requestedThemePreviewKey = String(query.get("theme_preview") || "").trim();
  const CFG = {
    ...MOCK_SOURCE.config,
    ...(MOCK ? MOCK.config : {}),
    ...(injectedConfig || {}),
  } as WebappConfig;
  startCheckoutTemplate(CFG);
  const docsDemoRouter = createDocsDemoRouter({
    currentSearchParams,
    getParentRouteConsumed: () => docsDemoParentRouteConsumed,
    isDocsDemo,
    isMockEnabled: () => Boolean(MOCK),
    routePrefix,
  });
  const cleanDocsDemoRouteQuery = docsDemoRouter.cleanRouteQuery;
  const docsDemoParentSearchParams = docsDemoRouter.parentSearchParams;
  const initialAdminSectionFromLocation = docsDemoRouter.initialAdminSectionFromLocation;
  const routePathnameFromLocation = docsDemoRouter.routePathnameFromLocation;
  const syncAppSectionPath = docsDemoRouter.syncAppSectionPath;
  const I18N: WebappRecord = injectedI18n || {};

  resetShellState({
    appLaunchTarget: isAppLaunchRoute ? readExternalAppLaunchTarget() : "",
    csrfToken: MOCK ? "" : readCookie(CSRF_COOKIE_NAME) || "",
    data: isPreviewBoard ? structuredCloneSafe(MOCK_DATA) : null,
    mode: isAppLaunchRoute ? "appLaunch" : isPreviewBoard ? "preview" : "loading",
    themePreference: readLocalThemePreference() || THEME_PREFERENCE_DEFAULT,
    systemColorScheme: systemColorSchemeFromMedia(),
    token: MOCK ? "local-preview" : "",
  });

  const docsDemoParentRouteConsumed = $derived(shellState.docsDemoParentRouteConsumed);
  const telegramSdkStatus = $derived(shellState.telegramSdkStatus);
  const telegramMiniAppInitData = $derived(shellState.telegramMiniAppInitData);
  const telegramHasLaunchParams = $derived(shellState.telegramHasLaunchParams);
  const mode = $derived(shellState.mode);
  const screen = $derived(shellState.screen);
  const data: WebappData | null = $derived(
    asWebappRecordOrNull(shellState.data) as WebappData | null
  );
  const user: UserProfile = $derived(asWebappRecord(data?.user) as UserProfile);
  const isAdmin = $derived(Boolean(user?.is_admin));
  // The theme editor's live preview sends its draft (lib/webapp/builderPreview.svelte.ts).
  const previewKind = builderPreviewKind(query.get("preview"));
  const builderPreview = createBuilderPreview(previewKind);
  // The logo set in the admin panel is drawn at once: CFG has the one the page began with.
  $effect(followShopLogo);
  const shownCfg = $derived(
    withPreviewLogin(shopLogo.url ? { ...CFG, logoUrl: shopLogo.url } : CFG, builderPreview.login)
  );
  const themePreviewKey = $derived(
    mode === "app" && isAdmin ? builderPreview.key || requestedThemePreviewKey : ""
  );
  const themePreviewDraft = $derived(
    builderPreview.draft || (themePreviewKey ? readThemePreviewDraft(themePreviewKey) : null)
  );
  const publicInstallSubscription: SubscriptionView | null = $derived(
    asWebappRecordOrNull(shellState.publicInstallSubscription) as SubscriptionView | null
  );
  const guestLanguage = $derived(shellState.guestLanguage);
  const emailAvatarUrl = $derived(shellState.emailAvatarUrl);
  const adminBundleApi: WebappRecord | null = $derived(
    asWebappRecordOrNull(shellState.adminBundleApi)
  );
  const adminBundleError = $derived(shellState.adminBundleError);
  const adminMountTarget = $derived(shellState.adminMountTarget);
  const adminActiveSection = $derived(shellState.adminActiveSection);
  const tg: TelegramWebApp | null = $derived(shellState.tg);
  const themePreference = $derived(shellState.themePreference);
  const systemColorScheme = $derived(shellState.systemColorScheme);
  let themePreferenceTouched = false;
  // What the shell says of the screen and the customer, for the theme's JavaScript.
  let themeState = $state.raw<ThemeEffectState>({ screen: "", sub: "none", traffic: "ok" });

  function setThemePreference(value: string): void {
    const normalized = normalizeThemePreference(value);
    themePreferenceTouched = true;
    shellState.themePreference = normalized;
    saveThemePreference(tg, normalized);
  }
  const demoAuthLogin = $derived(shellState.demoAuthLogin);
  const appActions: AppActionRuntime = $derived(shellState.appActions as AppActionRuntime);
  const telegramRuntime = createTelegramRuntime<TelegramWebApp | null>({
    scriptUrl: TELEGRAM_WEBAPP_SCRIPT_URL,
    bootTimeoutMs: TELEGRAM_SDK_BOOT_TIMEOUT_MS,
    actionTimeoutMs: TELEGRAM_SDK_ACTION_TIMEOUT_MS,
    miniAppAuthTimeoutMs: TELEGRAM_MINI_APP_AUTH_TIMEOUT_MS,
  });
  const telegramSdk = telegramRuntime.telegramSdk;
  const readTelegramMiniAppInitDataFromLocation = telegramRuntime.readInitDataFromLocation;
  const hasTelegramLaunchParams = telegramRuntime.hasLaunchParams;
  const loadTelegramSdk = telegramRuntime.load;
  function initialTelegram(): TelegramWebApp | null {
    return CFG.authProviders?.includes("telegram") ? tg : null;
  }

  const initialTg = initialTelegram();
  const { openAppLaunchTarget, openAppLink, openExternalLink, refreshAppLaunchTarget } =
    createExternalLinkRuntime({
      assignLocation: (url) => window.location.assign(url),
      getCurrentLang: () => currentLang,
      hasTelegramLaunchParams,
      refreshTelegram: telegramRuntime.refreshTelegram,
    });
  const i18n = createI18n({
    messages: I18N,
    defaultLang: "ru",
    supportedLanguages: Array.isArray(CFG.languages)
      ? CFG.languages.map((entry) => String(asWebappRecord(entry).code || ""))
      : [],
    getLang: () => user?.language_code || guestLanguage || CFG.language || "ru",
  });
  const normalizeLangCode = i18n.normalizeLangCode;
  const t = i18n.t;
  // Traffic figures follow the interface language.
  setTrafficUnitLabel(t("wa_unit_gb", {}, "GB"));
  $effect.pre(() => {
    setTrafficUnitLabel(t("wa_unit_gb", {}, "GB"));
  });
  const termUnitLabel = i18n.termUnitLabel;
  const languageName = i18n.languageName;
  $effect(() => {
    shellState.telegramHasLaunchParams = hasTelegramLaunchParams();
  });
  const appFactories = createAppFactories({
    CFG,
    MOCK,
    MOCK_SOURCE,
    adminBundleApi: () => adminBundleApi,
    adminBundleError: () => adminBundleError,
    canUseInstallGuides,
    cleanDocsDemoRouteQuery,
    currentSearchParams,
    csrfCookieName: CSRF_COOKIE_NAME,
    docsDemoParentSearchParams,
    getAppActions: () => appActions,
    getChangeConfirmOpen: () => changeConfirmOpen,
    getChangeModalOpen: () => changeModalOpen,
    getCurrentLang: () => currentLang,
    getData: () => data,
    getDemoAuthLogin: () => Boolean(demoAuthLogin),
    getDeviceTopupModalOpen: () => deviceTopupModalOpen,
    getIsAdmin: () => isAdmin,
    getMethods: () => methods,
    getPaymentModalOpen: () => paymentModalOpen,
    getPlans: () => plans,
    getRuntimeMockApi: () => runtimeMockApi,
    getScreen: () => screen,
    getSingleTariffMode: () => singleTariffMode,
    getSubscription: () => subscription,
    getTariffCatalog: () => tariffCatalog,
    getTariffMode: () => tariffMode,
    getTelegramMiniAppInitData: () => telegramMiniAppInitData,
    getTelegramNotificationsNeedPrompt: () => telegramNotificationsNeedPrompt,
    getTelegramOAuthClientId: () => telegramOAuthClientId,
    getTg: () => tg,
    getTopupModalOpen: () => topupModalOpen,
    getUser: () => user,
    hasEmailCodeLoginDeeplink,
    hasTelegramLaunchParams,
    initialTg,
    initialI18nLanguages: Object.keys(I18N),
    isDocsDemo,
    loadData,
    loadTelegramSdk,
    prepareTelegramMiniApp: telegramRuntime.prepareMiniApp,
    manualLogoutFlagKey: MANUAL_LOGOUT_FLAG_KEY,
    normalizeLangCode,
    openExternalLink,
    readCheckoutPromoDeeplink,
    readCheckoutDeeplink: () => initialCheckoutDeeplink || readCheckoutDeeplink(),
    readRenewalDeeplink,
    plansRouteRequested,
    readTelegramMiniAppInitDataFromLocation,
    routePathnameFromLocation,
    routePrefix,
    showToast,
    stripCheckoutPromoQueryFromUrl,
    stripCheckoutDeeplinkFromUrl,
    stripRenewalLoginQueryFromUrl,
    stripTopupQueryFromUrl,
    syncAppSectionPath,
    t,
    termUnitLabel,
    tariffAccessCode: initialCheckoutDeeplink?.accessCode || "",
    telegramNotificationsResumeCooldownMs: TELEGRAM_NOTIFICATIONS_RESUME_REFRESH_COOLDOWN_MS,
    telegramSdk,
    tick,
    updateI18nMessages: (messages) => {
      i18n.mergeMessages(messages);
    },
  });
  const {
    accountStore,
    actionsStore,
    adminRuntime,
    api,
    applyPostLoadBillingDeeplinks,
    authStore,
    billing,
    billingStore,
    bootRuntime,
    clearLanguageClickGuard,
    dataClient,
    ensureWebappLanguage,
    demoAuth,
    devicesStore,
    emailAvatarSync,
    hydrateSupportUnread,
    installGuidesStore,
    loadSectionData,
    rememberLanguage,
    resumeLifecycle,
    setPasswordLoginMode,
    serverStatusStore,
    stopPendingActivationWatch,
    supportStore,
    syncBodyScrollLock,
    syncLoadedRoute,
  } = appFactories;
  provideBannerMedia(dataClient.apiClient.apiBlob);

  $effect(() => {
    if (mode !== "app" || !data?.user) return;
    untrack(() => serverStatusStore.start());
    return () => serverStatusStore.stop();
  });

  const authState = $derived(authStore);
  const authStatus = $derived(authState.authStatus);
  const authBusy = $derived(Boolean(authState.authBusy));
  const telegramLoginBusy = $derived(Boolean(authState.telegramLoginBusy));
  const billingState = $derived(billingStore);
  const paymentModalOpen = $derived(Boolean(billingState.paymentModalOpen));
  const selectedTariffKey = $derived(String(billingState.selectedTariffKey || ""));
  const selectedPlan = $derived(billingState.selectedPlan);
  const topupModalOpen = $derived(Boolean(billingState.topupModalOpen));
  const topupKind = $derived(billingState.topupKind);
  const deviceTopupModalOpen = $derived(Boolean(billingState.deviceTopupModalOpen));
  const changeModalOpen = $derived(Boolean(billingState.changeModalOpen));
  const changeConfirmOpen = $derived(Boolean(billingState.changeConfirmOpen));
  const linkEmailOpen = $derived(Boolean(accountStore.linkEmailOpen));
  const setPasswordOpen = $derived(Boolean(accountStore.setPasswordOpen));
  const languageBusy = $derived(Boolean(accountStore.languageBusy));
  const trialActivationResult = $derived(actionsStore.trialActivationResult);

  const shellView: AppShellView = $derived(
    computeAppShellView({
      authBusy,
      authStatus,
      cfg: shownCfg,
      data,
      emailAvatarUrl,
      fallbackBrandTitle: FALLBACK_BRAND_TITLE,
      guestLanguage,
      hasTelegramLaunchParams: () => telegramHasLaunchParams,
      i18nMessages: I18N,
      isDemoAuthMock: () => demoAuth.isDemoAuthMock(),
      languageName,
      mockData: MOCK_DATA,
      mockEnabled: Boolean(MOCK),
      normalizeLangCode,
      readTelegramMiniAppInitDataFromLocation,
      screen,
      selectedTariffKey,
      telegramLoginBusy,
      telegramSdkStatus,
      tg,
      themePreviewDraft,
      themePreviewKey,
      themePreviewVariant: builderPreview.key ? builderPreview.variant : null,
      previewCustomer: builderPreview.key ? previewCustomer : null,
      themePreference,
      systemColorScheme,
      topupUnlockPercent: TRAFFIC_TOPUP_UNLOCK_PERCENT,
      t,
    })
  );

  const telegramNotificationsNeedPrompt = $derived(
    shellView.accountView.telegramNotificationsNeedPrompt
  );
  const brandTitle = $derived(shellView.appDataView.brandTitle);
  const devicesEnabled = $derived(shellView.appDataView.devicesEnabled);
  const emailAuthEnabled = $derived(shellView.appDataView.emailAuthEnabled);
  const faviconBrand = $derived(shellView.appDataView.faviconBrand);
  const installGuidesEnabled = $derived(shellView.appDataView.installGuidesEnabled);
  const methods = $derived(shellView.appDataView.methods);
  const partnerProgramEnabled = $derived(
    shellView.appDataView.partnerProgramEnabled || query.has("partner_scenario")
  );
  const referralProgramEnabled = $derived(shellView.appDataView.referralProgramEnabled);
  const plans = $derived(shellView.appDataView.plans);
  const subscription = $derived(shellView.appDataView.subscription);
  const supportEnabled = $derived(shellView.appDataView.supportEnabled);
  const selectedTariffPlans = $derived(shellView.billingView.selectedTariffPlans);
  const singleTariffMode = $derived(shellView.billingView.singleTariffMode);
  const tariffCatalog = $derived(shellView.billingView.tariffCatalog);
  const tariffMode = $derived(shellView.billingView.tariffMode);
  const currentLang = $derived(shellView.currentLang);
  const telegramOAuthClientId = $derived(shellView.telegramOAuthClientId);
  const effectiveThemeEntry = $derived(shellView.themeView.effectiveThemeEntry);
  const resolvedThemeKey = $derived(shellView.themeView.resolvedThemeKey);
  const previewThemeKey = $derived(shellView.themeView.previewThemeKey);
  const shellStyle = $derived(shellView.themeView.shellStyle);
  const toastPosition = $derived(toastPositionOf(shellView.themeView.shellLookAttributes));
  const shellTheme = createShellTheme({ view: () => shellView.themeView, telegram: () => tg });
  const toastTheme = $derived(shellView.themeView.toastTheme);
  const appModeViewState = $derived({
    ...shellState,
    cfg: shownCfg,
    checkoutDeeplink: initialCheckoutDeeplink,
    checkoutEntryRequested: Boolean(initialCheckoutDeeplink),
    checkoutPlans: ((CFG.checkoutPlans?.length ? CFG.checkoutPlans : plans) || []) as PlanView[],
    languageBusy,
    publicInstallSubscription,
    telegramPlatform: tg?.platform || "",
  });

  $effect(() => {
    shellState.demoAuthLogin = shellView.demoAuthLogin;
    shellState.telegramMiniAppInitData = shellView.telegramMiniAppInitData;
  });

  $effect(() => {
    supportStore.setActive(Boolean(mode === "app" && screen === "support" && supportEnabled));
  });

  shellTheme.apply();

  // Lets the server render the next first frame in the scheme the customer
  // sees. Admin screens and theme previews do not show the customer's theme.
  $effect(() => {
    if (screen === "admin" || previewThemeKey || previewing.on) return;
    rememberRenderedThemeScheme(
      effectiveThemeEntry?.active_variant || effectiveThemeEntry?.tokens?.color_scheme
    );
  });

  // Outside Telegram only: inside a Mini App the client reports its own scheme,
  // and the OS media query would fight it — a dark Telegram theme on a light
  // phone must stay dark.
  $effect(() => {
    if (tg) return;
    return watchMediaColorScheme((scheme) => {
      if (scheme) shellState.systemColorScheme = scheme;
    });
  });

  $effect(() => {
    const telegram = tg;
    if (!telegram) return;
    const scheme = telegramColorScheme(telegram);
    if (scheme) shellState.systemColorScheme = scheme;
    let disposed = false;
    void loadThemePreference(telegram).then((stored) => {
      if (disposed || themePreferenceTouched || previewing.on || !stored) return;
      shellState.themePreference = stored;
    });
    const stopWatching = watchTelegramColorScheme(telegram, (next) => {
      if (next) shellState.systemColorScheme = next;
    });
    return () => {
      disposed = true;
      stopWatching();
    };
  });

  $effect(() => {
    if (screen === "admin" && !isAdmin) {
      shellState.screen = "settings";
      shellState.activeTab = "settings";
    }
  });

  $effect(() => {
    applyFavicon(faviconBrand);
    applyDocumentTitle(brandTitle);
  });

  $effect(() => {
    syncBodyScrollLock(
      paymentModalOpen ||
        changeModalOpen ||
        changeConfirmOpen ||
        topupModalOpen ||
        deviceTopupModalOpen ||
        linkEmailOpen ||
        (emailAuthEnabled && setPasswordOpen)
    );
  });

  $effect(() => {
    closeDisabledEmailAuthDialogs({
      closeLinkEmailDialog: () => accountStore.closeLinkEmailDialog(),
      closeSetPasswordDialog: () => accountStore.closeSetPasswordDialog(),
      emailAuthEnabled,
      linkEmailOpen: linkEmailOpen && !accountStore.linkEmailForCheckout,
      setPasswordOpen,
    });
  });

  $effect(() => {
    syncShellBillingSelection({
      applyPatch: (patch) => billingStore.update((s) => ({ ...s, ...patch })),
      input: {
        methods,
        plans,
        selectedTariffPlans,
        singleTariffMode,
        tariffCatalog,
        tariffMode,
      },
      state: {
        paymentStep: billingState.paymentStep,
        selectedMethod: billingState.selectedMethod,
        selectedPlan,
        selectedTariffKey,
      },
    });
  });

  $effect(() => {
    syncShellEmailAvatar({
      email: user?.email,
      emailAvatarSync,
      setEmailAvatarUrl: (url) => {
        shellState.emailAvatarUrl = url;
      },
    });
  });

  function canUseInstallGuides() {
    return canUseSubscriptionInstallGuides({
      installGuidesEnabled,
      subscription,
    });
  }

  const popstateLifecycle = createPopstateLifecycle({
    adminRuntime,
    boot: bootRuntime.boot,
    canUseInstallGuides,
    currentSearchParams,
    getDevicesEnabled: () => devicesEnabled,
    getFallbackAdminSection: initialAdminSectionFromLocation,
    getIsAdmin: () => isAdmin,
    getPartnerProgramEnabled: () => partnerProgramEnabled,
    getReferralProgramEnabled: () => referralProgramEnabled,
    getSupportEnabled: () => supportEnabled,
    isDocsDemo,
    loadDevices: () => {
      devicesStore.loadDevices(devicesEnabled);
    },
    loadInstallGuides: () => {
      installGuidesStore.load();
    },
    loadPublicInstall: (shareToken) => appActions.loadPublicInstall(shareToken),
    loadSupport: () => {
      const ticketId = supportTicketIdFromPath(routePathnameFromLocation(), routePrefix);
      if (ticketId) {
        void supportStore.openTicket(ticketId, { skipPush: true });
      } else {
        supportStore.closeTicketView({ skipPush: true });
        void supportStore.loadList();
      }
    },
    routePathnameFromLocation,
    routePrefix,
    setPasswordLoginMode,
    showAdminUnavailable: () => {
      showToast(t("wa_unavailable"));
    },
    startSupportPolling: () => {
      supportStore.startPolling({ includeList: true });
    },
    syncAppSectionPath,
  });

  const appLoadExecutor = createAppLoadExecutor({
    adminRuntime,
    applyPostLoadBillingDeeplinks,
    currentSearchParams,
    dataClientLoadData: (options) => dataClient.loadData(options),
    ensureWebappLanguage,
    getModalState: () => ({
      paymentModalOpen: billingStore.paymentModalOpen,
      changeModalOpen,
      deviceTopupModalOpen,
      topupKind,
      topupModalOpen,
    }),
    getWindowSearch: () => window.location.search,
    hasDestination: () =>
      Boolean(initialCheckoutDeeplink || readCheckoutDeeplink() || readCheckoutPromoDeeplink()) ||
      cameForArrival(),
    hydrateSupportUnread,
    initialAdminSectionFromLocation,
    isDocsDemo: () => isDocsDemo,
    isMock: () => Boolean(MOCK),
    loadDeviceTopupOptions: () => billingStore.loadDeviceTopupOptions(),
    loadInstallGuides: () => installGuidesStore.load(),
    rememberLanguage,
    loadSectionData,
    loadTariffChangeOptions: () => billingStore.loadTariffChangeOptions(),
    loadTopupOptions: (kind) => billingStore.loadTopupOptions(kind),
    resetBillingSelection: (defaultMethod) => {
      billingStore.update((s) => ({
        ...s,
        selectedPlan: null,
        selectedTariffKey: "",
        paymentStep: "tariff",
        renewHwidDevices: true,
        selectedMethod: defaultMethod,
      }));
    },
    routePathnameFromLocation,
    routePrefix,
    showAdminUnavailable: () => {
      showToast(t("wa_unavailable"));
    },
    startCustomerPrefetch: (screen) =>
      startCustomerStartupPrefetch(dataClient.apiClient, {
        themeEffects: Boolean(CFG.adminThemeEffectsEnabled),
        sessionKey: () => JSON.stringify([shellState.token, shellState.csrfToken]),
        screen,
      }),
    syncLoadedRoute,
  });

  // The day and the plugins' events of the theme's effects, kept current in a long session.
  onMount(() => watchAppearanceTime());

  onMount(() => {
    // The sign-in screen of the settings' preview is a guest's: no session, no data.
    if (isPreviewBoard || previewKind === "login") return;
    if (isAppLaunchRoute) return;
    const onPopState = popstateLifecycle.handlePopstate;
    window.addEventListener("popstate", onPopState);
    const cleanupResumeLifecycle = resumeLifecycle.mount();
    let disposed = false;
    let started = false;
    const start = () => {
      if (disposed || started) return;
      started = true;
      bootRuntime.boot();
    };
    void captureAdvertising(api, start).then((context) => {
      if (disposed) return;
      if (
        !actionsStore.promoCode &&
        context?.offer_available &&
        context.offer_mode === "activation"
      ) {
        actionsStore.setPromoCode(context.offer_code || "");
      }
      start();
    });
    return () => {
      disposed = true;
      window.removeEventListener("popstate", onPopState);
      cleanupResumeLifecycle();
      authStore.stopTelegramLoginWatchdog();
      authStore.clearCooldownTimer();
      accountStore.clearLinkEmailResendTimer();
      accountStore.clearSetPasswordResendTimer();
      supportStore.closePolling();
      stopPendingActivationWatch();
      clearLanguageClickGuard();
      adminRuntime.cancelAdminAssetsPrefetch();
      syncBodyScrollLock(false);
      adminRuntime.destroyAdminMount();
      telegramRuntime.destroy();
    };
  });

  shellState.appActions = createShellAppActions({
    accountStore,
    actionsStore,
    adminRuntime,
    authStore,
    billing,
    billingStore,
    canUseInstallGuides,
    clearLanguageClickGuard,
    demoAuth,
    devicesStore,
    externalLinkActions: {
      openAppLaunchTarget,
      openAppLink,
      openExternalLink,
      refreshAppLaunchTarget,
    },
    getRoutePathname: routePathnameFromLocation,
    getSelectedPlan: () => selectedPlan,
    getShellView: () => shellView,
    getTrialActivationResult: () => trialActivationResult,
    installGuidesStore,
    loadData,
    refreshTelegram: telegramRuntime.refreshTelegram,
    routePrefix,
    showToast,
    supportStore,
    syncAppSectionPath,
    t,
  });

  const adminPanelProps: AdminPanelProps = $derived(
    buildAppAdminPanelProps({
      adminActiveSection,
      adminRuntime,
      api,
      apiBlob: dataClient.apiClient.apiBlob,
      appActions,
      cfg: CFG,
      getShellView: () => shellView,
      initialAdminSectionFromLocation,
      languageBusy,
      onLanguageChange: accountStore.updateAccountLanguage,
      routePathnameFromLocation,
      routePrefix,
      screen,
      showToast,
      t,
    })
  );

  let lastAdminMountTarget: HTMLElement | null = null;
  let lastAdminMountShouldMount = false;
  let lastAdminMountProps: AdminPanelProps | null = null;

  function sameAdminMountProps(left: AdminPanelProps | null, right: AdminPanelProps): boolean {
    if (!left) return false;
    const leftKeys = Object.keys(left);
    const rightKeys = Object.keys(right);
    return (
      leftKeys.length === rightKeys.length &&
      leftKeys.every((key) => Object.is(left[key], right[key]))
    );
  }

  $effect(() => {
    const shouldMount = Boolean(
      screen === "admin" && isAdmin && adminBundleApi && adminMountTarget
    );
    const target = adminMountTarget;
    if (
      target === lastAdminMountTarget &&
      shouldMount === lastAdminMountShouldMount &&
      sameAdminMountProps(lastAdminMountProps, adminPanelProps)
    ) {
      return;
    }
    lastAdminMountTarget = target;
    lastAdminMountShouldMount = shouldMount;
    lastAdminMountProps = { ...adminPanelProps };
    adminRuntime.syncAdminMount({ props: adminPanelProps, shouldMount, target });
  });

  async function loadData(options: AppLoadDataOptions = {}): Promise<WebappData> {
    return appLoadExecutor.loadData(options);
  }

  function showToast(message: unknown) {
    const text = String(message ?? "").trim();
    if (!text) return;
    sonnerToast(text, { duration: 2400 });
  }
</script>

<svelte:head>
  <title>{brandTitle}</title>
  <ShellThemeSheets
    view={shellView.themeView}
    theme={shellTheme}
    version={String(CFG.lookStyleSheetsVersion || "")}
  />
</svelte:head>

<Tooltip.Provider>
  <Toaster
    position={toastPosition}
    theme={toastTheme}
    duration={2400}
    visibleToasts={3}
    gap={10}
    offset={TOAST_OFFSET}
    mobileOffset={TOAST_OFFSET}
    style={shellStyle}
    toastOptions={{ class: "app-toast", unstyled: true }}
  />
  {#if isPreviewBoard}
    {const PreviewBoardComponent = $derived(previewBoardComponent)}
    <PreviewBoardComponent config={CFG} mockData={MOCK_DATA} />
  {:else}
    <AppModeContent
      {routePrefix}
      stores={appFactories}
      {shellView}
      {appActions}
      viewState={appModeViewState}
      controls={{ ...appFactories, t, termUnitLabel, setThemePreference }}
      bind:adminMountTarget={shellState.adminMountTarget}
      bind:themeState
      bind:languageMenuOpen={shellState.languageMenuOpen}
      bind:screen={shellState.screen}
    />
    <CheckoutWaiting label={t("wa_loading")} />
    {#if builderPreview.checkout}
      {#await import("./webapp/checkout/CheckoutPreviewOverlay.svelte") then overlay}
        <overlay.default
          checkout={builderPreview.checkout}
          tone={shellView.themeView.shellToneClass}
        />
      {/await}
    {/if}
  {/if}
</Tooltip.Provider>

<ThemeEffectsHost
  client={dataClient.apiClient}
  enabled={themeEffectsEnabled({
    mode,
    screen,
    user,
    previewKey: previewThemeKey,
    adminEffectsEnabled: Boolean(CFG.adminThemeEffectsEnabled),
  })}
  identity={themeEffectsIdentity(user)}
  themeKey={resolvedThemeKey}
  previewKey={previewThemeKey}
  context={{
    variant: effectiveThemeEntry?.active_variant === "light" ? "light" : "dark",
    colors: Object.fromEntries(
      Object.entries(effectiveThemeEntry?.tokens || {}).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string"
      )
    ),
    language: currentLang,
    reducedMotion: false,
  }}
  state={themeState}
/>
