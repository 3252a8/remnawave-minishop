<script lang="ts">
  import { canConnectDevice } from "$lib/webapp/connectLinks.js";
  import type { ThemeHomeLayout } from "$lib/webapp/homeLayout";
  import { supportChatInline, type ThemeScreenLayout } from "$lib/webapp/screenLayout";
  import type { ThemeNav } from "$lib/webapp/navItems";
  import type { HomeSubscriptionView } from "$lib/theme/looks";
  import { onMount, untrack } from "svelte";
  import { innerWidth } from "svelte/reactivity/window";
  import { getActionsStore, getSupportHelpStore } from "$lib/webapp/context";
  import { supportHelpActions } from "$lib/webapp/supportHelpActions.js";
  import { qrLoginSiteLabel } from "$lib/webapp/qrLogin.js";
  import { giftState } from "$lib/webapp/gifts.svelte.js";
  import { THEME_PREFERENCE_DEFAULT, type ThemeOption } from "$lib/webapp/themePreference.js";
  import type { AccountStore } from "../lib/webapp/stores/accountStore.js";
  import type { DevicesStore } from "../lib/webapp/stores/devicesStore.js";
  import type { SupportStore } from "../lib/webapp/stores/supportStore.js";
  import type { ServerStatusStore } from "../lib/webapp/stores/serverStatusStore.svelte.js";
  import type { ApiClient } from "../lib/webapp/publicApi.js";

  import { lazyScreen, whenIdle, type LazyScreen } from "../lib/webapp/lazyScreen.svelte.js";
  import { createScreenHold } from "../lib/webapp/screenHold.svelte.js";
  import { visibleMenuButtons } from "../lib/webapp/menuButtons.js";
  import { installTargetSearch } from "$lib/webapp/installTargets.js";
  import { miniAppPathFromStartParam } from "$lib/webapp/miniAppStartRoute.js";
  import { withRoutePrefix } from "../lib/webapp/routes.js";
  import { resolveProgramEntryPlacement } from "../lib/webapp/programEntryPolicy.js";
  import { authProviderName, buildExternalOAuthStartUrl } from "$lib/webapp/authHelpers";
  import {
    externalOAuthNeedsBrowser,
    openOAuthCabinetInBrowser,
  } from "$lib/webapp/externalOAuthBrowser";
  import { passkeyRegistrationBlockReason, registerPasskey } from "$lib/webapp/passkeys";
  import { createLoginRewardReceipt } from "$lib/webapp/loginRewardReceipt.svelte.js";
  import { rewardTerms } from "$lib/webapp/rewardPresentation";
  import RewardReceiptDialog from "$components/patterns/webapp/RewardReceiptDialog.svelte";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    DEFAULT_HOME_ELEMENT_VISIBILITY,
    type HomeElementVisibility,
    type ReferralBonusListMode,
    type ThemeEntry,
  } from "../lib/webapp/themeStyle.js";

  import UserExtensions from "./extensions/UserExtensions.svelte";
  import type { UserNavigationItem } from "$lib/webapp/extensionHost";
  import WebAppShell from "./WebAppShell.svelte";
  import HomeScreen from "./screens/HomeScreen.svelte";
  import ScreenLoading from "./screens/ScreenLoading.svelte";
  import SettingsScreen from "./screens/SettingsScreen.svelte";
  import NotificationSettingsScreen from "./screens/NotificationSettingsScreen.svelte";
  import BalanceTopupDialog from "./payment-dialogs/BalanceTopupDialog.svelte";
  import { followTariffLight } from "$lib/webapp/tariffLight.svelte";
  import type {
    AppSettings,
    BalanceView,
    BooleanAction,
    BrandConfig,
    CopyTextAction,
    DevicesData,
    LanguageOption,
    MenuButtonView,
    OpenLinkAction,
    PaymentMethodView,
    ReferralBonusDetail,
    ReferralState,
    StringAction,
    SubscriptionView,
    TermUnitLabel,
    Translate,
    TrialActivationResult,
    UserProfile,
    VoidAction,
  } from "$lib/webapp/types.js";

  type LoadDevicesAction = (force?: boolean) => void;

  type Props = {
    apiClient?: ApiClient;
    routePrefix?: string;
    api: ApiClient["api"];
    accountStore: AccountStore;
    activateTrial: VoidAction;
    activeTab?: string;
    appSettings?: AppSettings;
    balance?: BalanceView;
    applyPromo: VoidAction;
    autoRenewBusy?: boolean;
    brand?: BrandConfig;
    brandTitle?: string;
    canChangeTariff?: boolean;
    clearPromoFieldError: VoidAction;
    copyText: CopyTextAction;
    currentLang?: string;
    currentLanguageOption?: LanguageOption | null;
    currentTariffName?: string;
    devicesBusy?: boolean;
    devicesData?: DevicesData | null;
    devicesEnabled?: boolean;
    devicesErrorCode?: string;
    devicesIsError?: boolean;
    devicesLoaded?: boolean;
    devicesStatus?: string;
    devicesStore: DevicesStore;
    subscriptionReissueEnabled?: boolean;
    subscriptionReissueBusy?: boolean;
    openSubscriptionReissueDialog?: VoidAction;
    emailAuthEnabled?: boolean;
    notificationPreferencesEnabled?: boolean;
    goDevices: VoidAction;
    goHome: VoidAction;
    goInvite: VoidAction;
    goInstall: VoidAction;
    goPartner: VoidAction;
    partnerEnabled?: boolean;
    goSettings: VoidAction;
    goNotifications: VoidAction;
    goPaymentHistory: VoidAction;
    goSecurity: VoidAction;
    goTrial: VoidAction;
    goStatus: (parent?: "home" | "settings") => void;
    goSupport: VoidAction;
    hasActiveTariffSubscription?: boolean;
    hasMultipleTariffs?: boolean;
    hasUnlinkedIdentity?: boolean;
    isAdmin?: boolean;
    languageBusy?: boolean;
    languageClickGuard?: boolean;
    languageClickGuardArmed?: boolean;
    languageMenuOpen?: boolean;
    languageOptions?: LanguageOption[];
    linkTelegramAndActivateTrial: VoidAction;
    linkTelegramAndClaimReferralWelcome: VoidAction;
    linkTelegramBusy?: boolean;
    loadDevices: LoadDevicesAction;
    openAdminPanel: VoidAction;
    openAppLink: OpenLinkAction;
    openConnectLink: VoidAction;
    openDeviceTopupModal: VoidAction;
    openExternalLink: OpenLinkAction;
    openInstallOrConnect: VoidAction;
    openLinkEmailDialog: VoidAction;
    openPaymentModal: VoidAction;
    methods?: PaymentMethodView[];
    paymentMethodsDisplayMode?: "dropdown" | "buttons" | string;
    openPremiumTopupModal: VoidAction;
    openRegularTopupModal: VoidAction;
    openSetPasswordDialog: VoidAction;
    openTariffChangeModal: VoidAction;
    openTelegramNotificationsBot: VoidAction;
    openTrialInstallOrConnect: VoidAction;
    premiumTrafficTopupBarClickable?: boolean;
    premiumTrafficTopupUnlocked?: boolean;
    primaryPayActionLabel: () => string;
    privacyPolicyUrl?: string;
    profileAvatarUrl?: string;
    profileAvatarFallbackUrl?: string;
    profileEmail?: string;
    profileTelegramId?: string;
    promoBusy?: boolean;
    promoCode?: string;
    promoFieldError?: string;
    promoIsError?: boolean;
    promoStatus?: string;
    referral?: ReferralState;
    referralBonusDetails?: ReferralBonusDetail[];
    referralBonusListMode?: ReferralBonusListMode;
    referralBonusListCollapsible?: boolean;
    homeElementVisibility?: HomeElementVisibility;
    homeLayout?: ThemeHomeLayout | null;
    /** The order of «Bonuses» and of «Settings» a theme gives. */
    screenLayout?: ThemeScreenLayout | null;
    theme?: ThemeEntry | null;
    primaryColor?: string;
    themeNav?: ThemeNav | null;
    homeSubscriptionView?: HomeSubscriptionView | "";
    tariffOrder?: readonly string[];
    saveRewardChoice?: (choice: "days" | "balance") => Promise<boolean>;
    referralOneBonusPerReferee?: boolean;
    referralProgramEnabled?: boolean;
    referralWelcomeBonusDays?: number;
    regularTrafficTopupBarClickable?: boolean;
    regularTrafficTopupUnlocked?: boolean;
    screen?: string;
    serverStatusInternal?: boolean;
    serverStatusShowOnHome?: boolean;
    serverStatusUrl?: string;
    statusStore: ServerStatusStore;
    setLanguageMenuOpen: BooleanAction;
    setPromoCode: StringAction;
    subscription?: SubscriptionView;
    supportEnabled?: boolean;
    supportStore: SupportStore;
    supportUnreadCount?: number;
    supportUnreadLoaded?: boolean;
    supportUnreadLoading?: boolean;
    supportUrl?: string;
    themeOptions?: ThemeOption[];
    themePreference?: string;
    themeSwitcherVisible?: boolean;
    setThemePreference?: StringAction;
    t: Translate;
    telegramMiniAppContext?: boolean;
    telegramNotificationsNeedPrompt?: boolean;
    telegramNotificationsStartLink?: string;
    telegramNotificationsStatus?: string;
    telegramPlatform?: string;
    telegramProfileName?: string;
    termUnitLabel: TermUnitLabel;
    toggleAutoRenew: BooleanAction;
    trafficMode?: boolean;
    trialActivationError?: string;
    trialActivationResult?: TrialActivationResult | null;
    trialBusy?: boolean;
    user?: UserProfile;
    userAgreementUrl?: string;
    userLanguage?: string;
  };

  let {
    apiClient,
    routePrefix = "",
    api,
    accountStore,
    activateTrial,
    activeTab = "home",
    appSettings = {},
    balance = {} as BalanceView,
    applyPromo,
    autoRenewBusy = false,
    brand = {},
    brandTitle = "",
    canChangeTariff = false,
    clearPromoFieldError,
    copyText,
    currentLang = "ru",
    currentLanguageOption = null,
    currentTariffName = "",
    devicesBusy = false,
    devicesData = null,
    devicesEnabled = false,
    devicesErrorCode = "",
    devicesIsError = false,
    devicesLoaded = false,
    devicesStatus = "",
    devicesStore,
    subscriptionReissueEnabled = false,
    subscriptionReissueBusy = false,
    openSubscriptionReissueDialog = () => {},
    emailAuthEnabled = true,
    notificationPreferencesEnabled = true,
    goDevices,
    goHome,
    goInvite,
    goInstall,
    goPartner,
    partnerEnabled = false,
    goSettings,
    goNotifications,
    goPaymentHistory,
    goSecurity,
    goTrial,
    goStatus,
    goSupport,
    hasActiveTariffSubscription = false,
    hasMultipleTariffs = false,
    hasUnlinkedIdentity = false,
    isAdmin = false,
    languageBusy = false,
    languageClickGuard = false,
    languageClickGuardArmed = false,
    languageMenuOpen = $bindable(false),
    languageOptions = [],
    linkTelegramAndActivateTrial,
    linkTelegramAndClaimReferralWelcome,
    linkTelegramBusy = false,
    loadDevices,
    openAdminPanel,
    openAppLink,
    openConnectLink,
    openDeviceTopupModal,
    openExternalLink,
    openInstallOrConnect,
    openLinkEmailDialog,
    openPaymentModal,
    methods = [],
    paymentMethodsDisplayMode = "dropdown",
    openPremiumTopupModal,
    openRegularTopupModal,
    openSetPasswordDialog,
    openTariffChangeModal,
    openTelegramNotificationsBot,
    openTrialInstallOrConnect,
    premiumTrafficTopupBarClickable = false,
    premiumTrafficTopupUnlocked = false,
    primaryPayActionLabel,
    privacyPolicyUrl = "",
    profileAvatarUrl = "",
    profileAvatarFallbackUrl = "",
    profileEmail = "",
    profileTelegramId = "",
    promoBusy = false,
    promoCode = "",
    promoFieldError = "",
    promoIsError = false,
    promoStatus = "",
    referral = {},
    referralBonusDetails = [],
    referralBonusListMode = "plain",
    referralBonusListCollapsible = true,
    homeElementVisibility = DEFAULT_HOME_ELEMENT_VISIBILITY,
    homeLayout = null,
    screenLayout = null,
    theme = null,
    primaryColor = undefined,
    themeNav = null,
    homeSubscriptionView = "",
    tariffOrder = [],
    saveRewardChoice,
    referralOneBonusPerReferee = false,
    referralProgramEnabled = true,
    referralWelcomeBonusDays = 0,
    regularTrafficTopupBarClickable = false,
    regularTrafficTopupUnlocked = false,
    screen = "home",
    serverStatusInternal = false,
    serverStatusShowOnHome = false,
    serverStatusUrl = "",
    statusStore,
    setLanguageMenuOpen,
    setPromoCode,
    subscription = {},
    supportEnabled = false,
    supportStore,
    supportUnreadCount = 0,
    supportUnreadLoaded = false,
    supportUnreadLoading = false,
    supportUrl = "",
    themeOptions = [],
    themePreference = THEME_PREFERENCE_DEFAULT,
    themeSwitcherVisible = false,
    setThemePreference = () => {},
    t,
    telegramMiniAppContext = false,
    telegramNotificationsNeedPrompt = false,
    telegramNotificationsStartLink = "",
    telegramNotificationsStatus = "unknown",
    telegramPlatform = "",
    telegramProfileName = "",
    termUnitLabel,
    toggleAutoRenew,
    trafficMode = false,
    trialActivationError = "",
    trialActivationResult = null,
    trialBusy = false,
    user = {},
    userAgreementUrl = "",
    userLanguage = "",
  }: Props = $props();
  const actions = getActionsStore();

  // Everything past home and settings is fetched when the customer first opens
  // it. Support pulls in the rich text editor, which is by far the heaviest
  // thing the app can load, and most sessions never open any of these tabs.
  const installGuideScreen = lazyScreen(() => import("./screens/InstallGuideScreen.svelte"));
  const trialActivationScreen = lazyScreen(() => import("./screens/TrialActivationScreen.svelte"));
  const inviteScreen = lazyScreen(() => import("./screens/InviteScreen.svelte"));
  const partnerScreen = lazyScreen(() => import("./screens/partner/PartnerScreen.svelte"));
  const devicesScreen = lazyScreen(() => import("./screens/DevicesScreen.svelte"));
  const supportScreen = lazyScreen(() => import("./screens/SupportScreen.svelte"));
  const supportTicketScreen = lazyScreen(() => import("./screens/SupportTicketScreen.svelte"));
  const surveyScreen = lazyScreen(() => import("./screens/SurveyScreen.svelte"));
  const statusScreen = lazyScreen(() => import("./screens/StatusScreen.svelte"));
  const securityScreen = lazyScreen(() => import("./screens/SecurityScreen.svelte"));
  // Payment history renders the shared admin payment cells and table; loaded
  // eagerly it pulled those admin chunks, and through them the rich text
  // editor and the chart library, into every customer's first load.
  const paymentHistoryScreen = lazyScreen(() => import("./screens/PaymentHistoryScreen.svelte"));
  // The message editor behind the new-ticket form is the heaviest code the app
  // loads; the ticket list opens without it and asks for it afterwards.
  const ticketComposer = lazyScreen(
    () => import("$components/patterns/webapp/TicketComposer.svelte")
  );
  const lazyViews: Record<string, LazyScreen<unknown> | undefined> = {
    install: installGuideScreen,
    trial: trialActivationScreen,
    invite: inviteScreen,
    partner: partnerScreen,
    devices: devicesScreen,
    support: supportScreen,
    "support-ticket": supportTicketScreen,
    status: statusScreen,
    "payment-history": paymentHistoryScreen,
    security: securityScreen,
    surveys: surveyScreen,
  };
  // An opened ticket is a view of its own because it has its own chunk; a theme that
  // shows the conversation as a block keeps the list and draws the ticket in it.
  const chatInline = $derived(
    supportChatInline(screenLayout?.support ?? null, (innerWidth.current ?? 0) >= 1024)
  );
  const view = $derived(
    screen === "support" && supportStore.openedTicketId && !chatInline ? "support-ticket" : screen
  );
  // The previous screen stays up while the chunk of the next one is on its way:
  // dropping it first left an empty content area on every first visit.
  const hold = createScreenHold(untrack(() => view));
  const shownView = $derived(hold.current);
  const shownScreen = $derived(shownView === "support-ticket" ? "support" : shownView);
  const loadingView = $derived(lazyViews[shownView]?.component ? undefined : lazyViews[shownView]);
  let surveyClosedOpen = $state(false);
  const supportHelpStore = getSupportHelpStore();
  const supportHelpAvailable = $derived(
    supportHelpStore.revision > 0 || appSettings?.support_help_enabled === true
  );
  let supportVisit = $state(0);
  const visitSupport = () => {
    goSupport();
    supportVisit += 1;
  };

  function showSurveyClosed() {
    if (screen === "surveys") goHome();
    surveyClosedOpen = true;
  }

  $effect(() => {
    lazyViews[view]?.load();
    // The screen one tap away: the list behind a ticket, security under settings.
    if (view === "support-ticket") supportScreen.load();
    else if (view === "support" && supportHelpAvailable) void supportHelpStore.load();
    else if (view === "settings") securityScreen.load();
  });
  $effect(() => {
    const next = lazyViews[view];
    // A ticket closed on the way out has nothing left to keep on display.
    const ticketClosed = hold.current === "support-ticket" && !supportStore.openedTicketId;
    hold.request(view, !next || Boolean(next.component) || next.failed || ticketClosed);
  });
  $effect(() => hold.dispose);

  // The chunks of the bottom navigation warm up behind the first screen, so a first visit has
  // no loading placeholder. Support stays on demand: its rich text editor is why screens are lazy.
  onMount(() =>
    whenIdle(() => {
      inviteScreen.load();
      installGuideScreen.load();
      if (devicesEnabled) devicesScreen.load();
    })
  );

  const authProviders = $derived(
    (appSettings.auth_providers || appSettings.authProviders || []) as string[]
  );
  const programEntryPlacement = $derived(
    resolveProgramEntryPlacement({
      partnerProgramEnabled: partnerEnabled,
      referralProgramEnabled,
      giftsAvailable:
        appSettings?.gifts_enabled === true ||
        giftState.enabled ||
        giftState.gifts.length > 0 ||
        Boolean(giftState.token || giftState.pending),
    })
  );
  const menuButtons = $derived(
    visibleMenuButtons(
      Array.isArray(appSettings?.menu_buttons)
        ? (appSettings.menu_buttons as MenuButtonView[])
        : [],
      telegramMiniAppContext
    )
  );
  let balanceTopupOpen = $state(false);
  let loginMethodBusy = $state(false);
  let loginMethodStatus = $state("");
  const loginReward = createLoginRewardReceipt(() => user);

  function loginMethodNeedsBrowser(method: string): boolean {
    return method === "passkey"
      ? passkeyRegistrationBlockReason(telegramMiniAppContext) === "telegram_mini_app"
      : externalOAuthNeedsBrowser(method, telegramMiniAppContext);
  }

  async function linkLoginMethod(method: string) {
    if (loginMethodBusy) return;
    loginMethodStatus = "";
    if (loginMethodNeedsBrowser(method)) {
      openOAuthCabinetInBrowser(withRoutePrefix("/settings/security", routePrefix));
      return;
    }
    loginReward.remember(method);
    if (method === "telegram") {
      await accountStore.linkTelegramFromSettings();
    } else if (method === "email") {
      openLinkEmailDialog();
    } else if (method === "passkey") {
      loginMethodBusy = true;
      try {
        await registerPasskey(api, brandTitle || t("wa_security_passkey_default_name"));
        window.location.reload();
      } catch (error) {
        loginMethodStatus = t(
          error instanceof Error && error.message === "passkey_unsupported"
            ? "wa_security_passkey_unsupported"
            : "wa_security_passkey_failed"
        );
      } finally {
        loginMethodBusy = false;
      }
    } else {
      window.location.assign(buildExternalOAuthStartUrl(method, "link", currentLang));
    }
  }

  function claimReferralWelcome() {
    loginReward.remember("telegram");
    linkTelegramAndClaimReferralWelcome();
  }

  const loginMethodLink = $derived({
    start: linkLoginMethod,
    needsBrowser: loginMethodNeedsBrowser,
    busy: loginMethodBusy || linkTelegramBusy,
    status: loginMethodStatus,
  });

  function openMenuButton(button: MenuButtonView): void {
    if (button.kind === "page") {
      openExternalLink(withRoutePrefix(String(button.target || ""), routePrefix));
      return;
    }
    if (button.kind !== "webapp") {
      openExternalLink(String(button.target || ""));
      return;
    }
    switch (button.target) {
      case "plans":
        openPaymentModal();
        break;
      case "install":
        goInstall();
        window.history.replaceState(
          null,
          "",
          `${window.location.pathname}${installTargetSearch(window.location.search, { platform: String(button.platform || ""), app: String(button.app || "") })}${window.location.hash}`
        );
        window.dispatchEvent(new PopStateEvent("popstate"));
        break;
      case "trial":
        goTrial();
        break;
      case "invite":
        goInvite();
        break;
      case "partner":
        goPartner();
        break;
      case "devices":
        goDevices();
        break;
      case "support":
        visitSupport();
        break;
      case "settings":
        goSettings();
        break;
      case "security":
        goSecurity();
        break;
      case "notifications":
        goNotifications();
        break;
      case "payment-history":
        goPaymentHistory();
        break;
      case "status":
        goStatus("settings");
        break;
      default: {
        const path = miniAppPathFromStartParam(`page_${button.target}`);
        if (!path) return goHome();
        const url = new URL(window.location.href);
        url.pathname = withRoutePrefix(path, routePrefix);
        window.history.pushState(null, "", url);
        window.dispatchEvent(new PopStateEvent("popstate"));
      }
    }
  }
  /** How far the theme puts the blocks of the screen shown now from its sides. */
  const sidePad = $derived.by(() => {
    if (shownScreen === "home") return homeLayout?.spacing.pad;
    const name = shownScreen === "invite" ? "bonuses" : shownScreen;
    return screenLayout?.[name as keyof ThemeScreenLayout]?.spacing.pad;
  });
  let extensionNavigation = $state<UserNavigationItem[]>([]);
  // The background «Light of the tariff» takes the colour of the customer's tariff.
  followTariffLight(
    () => String(subscription?.tariff_key || ""),
    () => Boolean(user?.id)
  );
  let extensionParent = $state("");
  let extensionSections = $state<string[]>([]);
</script>

<WebAppShell
  nav={themeNav}
  {extensionNavigation}
  screen={shownScreen}
  activeTab={extensionParent || activeTab}
  {brandTitle}
  {brand}
  {sidePad}
  {devicesEnabled}
  supportEnabled={supportEnabled || extensionSections.includes("support")}
  {supportUnreadCount}
  {supportUnreadLoading}
  {supportUnreadLoaded}
  {hasUnlinkedIdentity}
  {isAdmin}
  {openAdminPanel}
  {goDevices}
  {goHome}
  {goInvite}
  {goPartner}
  bonusesNavigationVisible={programEntryPlacement.bonusesNavigationVisible ||
    extensionSections.includes("invite")}
  partnerNavigationVisible={programEntryPlacement.partnerNavigationVisible}
  partnerSettingsVisible={programEntryPlacement.partnerSettingsVisible}
  goSupport={visitSupport}
  {goSettings}
  {goNotifications}
  {goPaymentHistory}
  {goSecurity}
  {t}
>
  <UserExtensions
    client={apiClient}
    userId={String(user?.id ?? "")}
    screen={shownScreen}
    language={currentLang}
    {t}
    {routePrefix}
    context={{
      screen: shownScreen,
      subscription,
      ticketId: supportStore.openedTicketId || null,
    }}
    bind:navigation={extensionNavigation}
    bind:parentSection={extensionParent}
    bind:sections={extensionSections}
  >
    {#if loadingView}
      <ScreenLoading screen={loadingView} {t} />
    {:else if shownView === "home"}
      {#key user?.id}
        <HomeScreen
          {devicesData}
          {loadDevices}
          api={apiClient?.api}
          account={String(user?.id ?? "")}
          language={currentLang}
          surveyApi={api}
          onSurveyClosed={showSurveyClosed}
          loginMethodRewards={user.login_method_rewards}
          {loginMethodLink}
          {routePrefix}
          {appSettings}
          {balance}
          {brand}
          {brandTitle}
          {canChangeTariff}
          {currentTariffName}
          {hasActiveTariffSubscription}
          {hasMultipleTariffs}
          {premiumTrafficTopupBarClickable}
          {premiumTrafficTopupUnlocked}
          {regularTrafficTopupBarClickable}
          {regularTrafficTopupUnlocked}
          {referral}
          {subscription}
          {autoRenewBusy}
          {linkTelegramBusy}
          {telegramNotificationsNeedPrompt}
          {telegramNotificationsStartLink}
          {telegramNotificationsStatus}
          {termUnitLabel}
          {trafficMode}
          {trialBusy}
          {activateTrial}
          {toggleAutoRenew}
          {linkTelegramAndActivateTrial}
          linkTelegramAndClaimReferralWelcome={claimReferralWelcome}
          {openTelegramNotificationsBot}
          openConnectLink={openInstallOrConnect}
          {openPaymentModal}
          openCheckoutPromo={(code, planId) => actions.openCheckoutWithPromo(code, planId)}
          openBalanceTopup={() => (balanceTopupOpen = true)}
          {openRegularTopupModal}
          {openPremiumTopupModal}
          {openTariffChangeModal}
          {goSecurity}
          goStatus={() => goStatus("home")}
          {openExternalLink}
          {serverStatusShowOnHome}
          {homeElementVisibility}
          {homeLayout}
          {homeSubscriptionView}
          {tariffOrder}
          {statusStore}
          {primaryPayActionLabel}
          {t}
        />
      {/key}
    {:else if shownView === "install" && installGuideScreen.component}
      {const Screen = $derived(installGuideScreen.component)}
      <Screen
        {currentLang}
        {telegramPlatform}
        {user}
        {subscription}
        {goHome}
        {openConnectLink}
        {openExternalLink}
        {openAppLink}
        {copyText}
        {t}
      />
    {:else if shownView === "trial" && trialActivationScreen.component}
      {const Screen = $derived(trialActivationScreen.component)}
      <Screen
        {appSettings}
        {brand}
        {brandTitle}
        {subscription}
        {trialBusy}
        {linkTelegramBusy}
        trialResult={trialActivationResult}
        trialError={trialActivationError}
        {activateTrial}
        {linkTelegramAndActivateTrial}
        openSecurity={goSecurity}
        openInstallOrConnect={openTrialInstallOrConnect}
        {goHome}
        {t}
      />
    {:else if shownView === "invite" && inviteScreen.component}
      {const Screen = $derived(inviteScreen.component)}
      <Screen
        {referral}
        language={currentLang}
        {routePrefix}
        {referralProgramEnabled}
        giftsEnabled={appSettings?.gifts_enabled === true}
        {referralBonusDetails}
        {referralBonusListMode}
        {referralBonusListCollapsible}
        bonusesLayout={screenLayout?.bonuses ?? null}
        {telegramMiniAppContext}
        {brandTitle}
        {referralOneBonusPerReferee}
        {saveRewardChoice}
        {referralWelcomeBonusDays}
        {promoCode}
        {promoFieldError}
        {promoBusy}
        {promoIsError}
        {promoStatus}
        {applyPromo}
        {setPromoCode}
        {clearPromoFieldError}
        {copyText}
        {t}
      />
    {:else if shownView === "partner" && partnerScreen.component}
      {const Screen = $derived(partnerScreen.component)}
      <Screen
        {api}
        {copyText}
        {routePrefix}
        goBack={activeTab === "settings" ? goSettings : undefined}
        {t}
      />
    {:else if shownView === "devices" && devicesScreen.component}
      {const Screen = $derived(devicesScreen.component)}
      <Screen
        account={String(user?.id ?? "")}
        devicesLayout={screenLayout?.devices ?? null}
        language={currentLang}
        {devicesBusy}
        devicesData={devicesData || undefined}
        {devicesIsError}
        {devicesLoaded}
        {devicesErrorCode}
        {devicesStatus}
        {subscription}
        {loadDevices}
        openConnect={canConnectDevice(appSettings, subscription) ? openInstallOrConnect : null}
        openDeviceDisconnectDialog={devicesStore.openDeviceDisconnectDialog}
        openDeviceRenameDialog={devicesStore.openDeviceRenameDialog}
        {openDeviceTopupModal}
        {openPaymentModal}
        {t}
      />
    {:else if shownView === "support-ticket" && supportTicketScreen.component}
      {const Screen = $derived(supportTicketScreen.component)}
      <Screen
        maxBodyLength={appSettings?.support_ticket_max_body_length || 4000}
        locale={currentLang}
        {brand}
        {user}
        userAvatarUrl={profileAvatarUrl}
        userAvatarFallbackUrl={profileAvatarFallbackUrl}
        userInitials={telegramProfileName ? telegramProfileName.slice(0, 2).toUpperCase() : "U"}
        {t}
      />
    {:else if shownView === "support" && supportScreen.component}
      {const Screen = $derived(supportScreen.component)}
      <Screen
        composer={ticketComposer}
        supportLayout={screenLayout?.support ?? null}
        {brand}
        userAvatarUrl={profileAvatarUrl}
        userAvatarFallbackUrl={profileAvatarFallbackUrl}
        userInitials={telegramProfileName ? telegramProfileName.slice(0, 2).toUpperCase() : "U"}
        maxSubjectLength={appSettings?.support_ticket_max_subject_length || 160}
        locale={currentLang}
        maxBodyLength={appSettings?.support_ticket_max_body_length || 4000}
        {routePrefix}
        {user}
        helpAvailable={supportHelpAvailable}
        helpActions={supportHelpActions({
          t,
          settings: appSettings,
          subscription,
          devicesEnabled,
          trafficTopupAvailable: regularTrafficTopupBarClickable,
          payLabel: primaryPayActionLabel,
          openInstall: openInstallOrConnect,
          openPayment: openPaymentModal,
          openTrafficTopup: openRegularTopupModal,
          openDevices: goDevices,
          openPaymentHistory: goPaymentHistory,
          openLink: openAppLink,
        })}
        visit={supportVisit}
        {t}
      />
    {:else if shownView === "settings"}
      <SettingsScreen
        {api}
        settingsLayout={screenLayout?.settings ?? null}
        {user}
        {authProviders}
        {loginMethodLink}
        {theme}
        {primaryColor}
        {subscription}
        {currentTariffName}
        qrLoginEnabled={authProviders.includes("qr")}
        qrLoginSite={qrLoginSiteLabel(appSettings.public_url)}
        {routePrefix}
        {currentLang}
        {currentLanguageOption}
        {emailAuthEnabled}
        {notificationPreferencesEnabled}
        {isAdmin}
        {languageBusy}
        {languageClickGuard}
        {languageClickGuardArmed}
        bind:languageMenuOpen
        {languageOptions}
        {menuButtons}
        {privacyPolicyUrl}
        {profileAvatarUrl}
        {profileAvatarFallbackUrl}
        {profileEmail}
        {profileTelegramId}
        {balance}
        partnerSettingsVisible={programEntryPlacement.partnerSettingsVisible}
        promoActivationVisible={programEntryPlacement.promoSettingsVisible}
        {promoBusy}
        {promoCode}
        {promoFieldError}
        {promoIsError}
        {promoStatus}
        {serverStatusUrl}
        {serverStatusInternal}
        {supportUrl}
        {themeOptions}
        {themePreference}
        {themeSwitcherVisible}
        {setThemePreference}
        {telegramNotificationsNeedPrompt}
        {telegramNotificationsStartLink}
        {telegramNotificationsStatus}
        {telegramProfileName}
        {userAgreementUrl}
        {userLanguage}
        {hasUnlinkedIdentity}
        showLogout={!telegramMiniAppContext}
        {openTelegramNotificationsBot}
        logout={accountStore.logout}
        {openAdminPanel}
        openPartner={goPartner}
        {openExternalLink}
        openBalanceTopup={() => (balanceTopupOpen = true)}
        {openMenuButton}
        openNotifications={goNotifications}
        openPaymentHistory={goPaymentHistory}
        openSecurity={goSecurity}
        openServerStatus={() => goStatus("settings")}
        {applyPromo}
        {clearPromoFieldError}
        {setLanguageMenuOpen}
        {setPromoCode}
        {t}
        updateAccountLanguage={accountStore.updateAccountLanguage}
      />
    {:else if shownView === "notifications" && notificationPreferencesEnabled}
      <NotificationSettingsScreen {api} {emailAuthEnabled} {goSettings} {t} {user} />
    {:else if shownView === "payment-history" && paymentHistoryScreen.component}
      {const Screen = $derived(paymentHistoryScreen.component)}
      <Screen {api} {copyText} {currentLang} {goSettings} {t} />
    {:else if shownView === "security" && securityScreen.component}
      {const Screen = $derived(securityScreen.component)}
      <Screen
        {api}
        {authProviders}
        {currentLang}
        {emailAuthEnabled}
        emailChangeEnabled={Boolean(appSettings.email_address_change_enabled ?? true)}
        {goSettings}
        {loginMethodLink}
        onrewardreceipt={loginReward.open}
        {openSetPasswordDialog}
        {subscriptionReissueBusy}
        subscriptionReissueVisible={subscriptionReissueEnabled && Boolean(subscription?.active)}
        {openSubscriptionReissueDialog}
        {t}
        {telegramMiniAppContext}
        {user}
      />
    {:else if shownView === "surveys" && surveyScreen.component}
      {const Screen = $derived(surveyScreen.component)}
      <Screen
        {api}
        account={String(user?.id ?? "")}
        {t}
        {goHome}
        language={currentLang}
        onclosed={showSurveyClosed}
      />
    {:else if shownView === "status" && statusScreen.component}
      {const Screen = $derived(statusScreen.component)}
      <Screen
        {currentLang}
        {statusStore}
        goHome={activeTab === "settings" ? goSettings : goHome}
        {openExternalLink}
        {t}
      />
    {/if}
  </UserExtensions>
  {#if surveyClosedOpen}
    <Dialog
      open
      portal
      title={t("wa_survey_closed")}
      closeLabel={t("wa_close")}
      onclose={() => (surveyClosedOpen = false)}
    >
      <Button class="wide" onclick={() => (surveyClosedOpen = false)}>{t("wa_ok")}</Button>
    </Dialog>
  {/if}
  {#if loginReward.opened && loginReward.opened.status !== "available"}
    <RewardReceiptDialog
      title={t("wa_login_reward_receipt_title", {
        method: authProviderName(loginReward.opened.method, t),
      })}
      status={loginReward.opened.status}
      rewards={rewardTerms(loginReward.opened, t, currentLang)}
      {t}
      onclose={() => loginReward.open(null)}
    />
  {/if}
  {#if balance.enabled}
    <BalanceTopupDialog
      {api}
      bind:open={balanceTopupOpen}
      {balance}
      {methods}
      {paymentMethodsDisplayMode}
      {openExternalLink}
      {currentLang}
      {t}
    />
  {/if}
</WebAppShell>
