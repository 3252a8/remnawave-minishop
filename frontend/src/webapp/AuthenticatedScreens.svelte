<script lang="ts">
  import { onMount } from "svelte";
  import { getActionsStore } from "$lib/webapp/context";
  import { qrLoginSiteLabel } from "$lib/webapp/qrLogin.js";
  import { giftState } from "$lib/webapp/gifts.svelte.js";
  import { THEME_PREFERENCE_DEFAULT, type ThemeOption } from "$lib/webapp/themePreference.js";
  import type { AccountStore } from "../lib/webapp/stores/accountStore.js";
  import type { DevicesStore } from "../lib/webapp/stores/devicesStore.js";
  import type { SupportStore } from "../lib/webapp/stores/supportStore.js";
  import type { ServerStatusStore } from "../lib/webapp/stores/serverStatusStore.svelte.js";
  import type { ApiClient } from "../lib/webapp/publicApi.js";

  import { lazyScreen } from "../lib/webapp/lazyScreen.svelte.js";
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
  import { rewardTerms, type LoginMethodReward } from "$lib/webapp/rewardPresentation";
  import RewardReceiptDialog from "$components/patterns/webapp/RewardReceiptDialog.svelte";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    DEFAULT_HOME_ELEMENT_VISIBILITY,
    type HomeElementVisibility,
    type ReferralBonusListMode,
  } from "../lib/webapp/themeStyle.js";

  import UserExtensions from "./extensions/UserExtensions.svelte";
  import type { UserNavigationItem } from "$lib/webapp/extensionHost";
  import WebAppShell from "./WebAppShell.svelte";
  import HomeScreen from "./screens/HomeScreen.svelte";
  import ScreenLoading from "./screens/ScreenLoading.svelte";
  import SettingsScreen from "./screens/SettingsScreen.svelte";
  import NotificationSettingsScreen from "./screens/NotificationSettingsScreen.svelte";
  import SecurityScreen from "./screens/SecurityScreen.svelte";
  import BalanceTopupDialog from "./payment-dialogs/BalanceTopupDialog.svelte";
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
    saveRewardChoice?: (choice: "days" | "balance") => Promise<boolean>;
    referralOneBonusPerReferee?: boolean;
    referralProgramEnabled?: boolean;
    referralWelcomeBonusDays?: number;
    regularTrafficTopupBarClickable?: boolean;
    regularTrafficTopupUnlocked?: boolean;
    screen?: string;
    serverStatusInternal?: boolean;
    serverStatusShowOnHome?: boolean;
    compactHomeEnabled?: boolean;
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
    saveRewardChoice,
    referralOneBonusPerReferee = false,
    referralProgramEnabled = true,
    referralWelcomeBonusDays = 0,
    regularTrafficTopupBarClickable = false,
    regularTrafficTopupUnlocked = false,
    screen = "home",
    serverStatusInternal = false,
    serverStatusShowOnHome = false,
    compactHomeEnabled = false,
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
  // Payment history renders the shared admin payment cells and table; loaded
  // eagerly it pulled those admin chunks, and through them the rich text
  // editor and the chart library, into every customer's first load.
  const paymentHistoryScreen = lazyScreen(() => import("./screens/PaymentHistoryScreen.svelte"));
  let surveyClosedOpen = $state(false);

  function showSurveyClosed() {
    if (screen === "surveys") goHome();
    surveyClosedOpen = true;
  }

  $effect(() => {
    if (screen === "install") installGuideScreen.load();
    else if (screen === "trial") trialActivationScreen.load();
    else if (screen === "invite") inviteScreen.load();
    else if (screen === "partner") partnerScreen.load();
    else if (screen === "devices") devicesScreen.load();
    else if (screen === "support") {
      supportScreen.load();
      if (supportStore.openedTicketId) supportTicketScreen.load();
    } else if (screen === "status") statusScreen.load();
    else if (screen === "payment-history") paymentHistoryScreen.load();
    else if (screen === "surveys") surveyScreen.load();
  });

  // Warm the chunks of the bottom navigation sections once the first screen is
  // up, so a first visit renders the section instead of a loading placeholder.
  // Support stays on demand: its rich text editor is the reason screens are lazy.
  onMount(() => {
    const warm = () => {
      inviteScreen.load();
      installGuideScreen.load();
      if (devicesEnabled) devicesScreen.load();
    };
    if (typeof window.requestIdleCallback === "function") {
      const idle = window.requestIdleCallback(warm, { timeout: 4000 });
      return () => window.cancelIdleCallback(idle);
    }
    const timer = window.setTimeout(warm, 2000);
    return () => window.clearTimeout(timer);
  });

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
  let openedLoginReward = $state<LoginMethodReward | null>(null);
  const rewardAttemptKey = $derived(
    user.account_id || user.id ? `minishop:link-reward:${user.account_id || user.id}` : ""
  );

  function rememberLoginReward(method: string) {
    if (
      !rewardAttemptKey ||
      !user.login_method_rewards?.some(
        (reward) => reward.method === method && reward.status === "available"
      )
    )
      return;
    try {
      sessionStorage.setItem(rewardAttemptKey, method);
    } catch {
      // Receipts remain available in Security when browser storage is unavailable.
    }
  }

  $effect(() => {
    const rewards = user.login_method_rewards;
    if (!rewardAttemptKey || !rewards?.length) return;
    try {
      const method = sessionStorage.getItem(rewardAttemptKey);
      const receipt = rewards.find(
        (reward) => reward.method === method && reward.status !== "available"
      );
      if (receipt) {
        sessionStorage.removeItem(rewardAttemptKey);
        openedLoginReward = receipt;
      }
    } catch {
      // Receipts remain available in Security when browser storage is unavailable.
    }
  });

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
    rememberLoginReward(method);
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
    rememberLoginReward("telegram");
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
        goSupport();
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
  let extensionNavigation = $state<UserNavigationItem[]>([]);
  let extensionParent = $state("");
  let extensionSections = $state<string[]>([]);
</script>

<WebAppShell
  {extensionNavigation}
  {screen}
  activeTab={extensionParent || activeTab}
  {brandTitle}
  {brand}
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
  {goSupport}
  {goSettings}
  {goNotifications}
  {goPaymentHistory}
  {goSecurity}
  {t}
>
  <UserExtensions
    client={apiClient}
    userId={String(user?.id ?? "")}
    {screen}
    language={currentLang}
    {t}
    {routePrefix}
    context={{ screen, subscription, ticketId: supportStore.openedTicketId || null }}
    bind:navigation={extensionNavigation}
    bind:parentSection={extensionParent}
    bind:sections={extensionSections}
  >
    {#if screen === "home"}
      {#key user?.id}
        <HomeScreen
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
          {compactHomeEnabled}
          {homeElementVisibility}
          {statusStore}
          {primaryPayActionLabel}
          {t}
        />
      {/key}
    {:else if screen === "install"}
      {#if installGuideScreen.component}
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
      {:else}
        <ScreenLoading screen={installGuideScreen} {t} />
      {/if}
    {:else if screen === "trial"}
      {#if trialActivationScreen.component}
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
      {:else}
        <ScreenLoading screen={trialActivationScreen} {t} />
      {/if}
    {:else if screen === "invite"}
      {#if inviteScreen.component}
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
      {:else}
        <ScreenLoading screen={inviteScreen} {t} />
      {/if}
    {:else if screen === "partner"}
      {#if partnerScreen.component}
        {const Screen = $derived(partnerScreen.component)}
        <Screen
          {api}
          {copyText}
          {routePrefix}
          goBack={activeTab === "settings" ? goSettings : undefined}
          {t}
        />
      {:else}
        <ScreenLoading screen={partnerScreen} {t} />
      {/if}
    {:else if screen === "devices"}
      {#if devicesScreen.component}
        {const Screen = $derived(devicesScreen.component)}
        <Screen
          account={String(user?.id ?? "")}
          {devicesBusy}
          devicesData={devicesData || undefined}
          {devicesIsError}
          {devicesLoaded}
          {devicesErrorCode}
          {devicesStatus}
          {subscription}
          {loadDevices}
          openDeviceDisconnectDialog={devicesStore.openDeviceDisconnectDialog}
          openDeviceRenameDialog={devicesStore.openDeviceRenameDialog}
          {openDeviceTopupModal}
          {openPaymentModal}
          {t}
        />
      {:else}
        <ScreenLoading screen={devicesScreen} {t} />
      {/if}
    {:else if screen === "support"}
      {#if supportStore.openedTicketId}
        {#if supportTicketScreen.component}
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
        {:else}
          <ScreenLoading screen={supportTicketScreen} {t} />
        {/if}
      {:else if supportScreen.component}
        {const Screen = $derived(supportScreen.component)}
        <Screen
          maxSubjectLength={appSettings?.support_ticket_max_subject_length || 160}
          locale={currentLang}
          maxBodyLength={appSettings?.support_ticket_max_body_length || 4000}
          {routePrefix}
          {user}
          {t}
        />
      {:else}
        <ScreenLoading screen={supportScreen} {t} />
      {/if}
    {:else if screen === "settings"}
      <SettingsScreen
        {api}
        qrLoginEnabled={(
          (appSettings.auth_providers || appSettings.authProviders || []) as string[]
        ).includes("qr")}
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
    {:else if screen === "notifications" && notificationPreferencesEnabled}
      <NotificationSettingsScreen {api} {emailAuthEnabled} {goSettings} {t} {user} />
    {:else if screen === "payment-history"}
      {#if paymentHistoryScreen.component}
        {const Screen = $derived(paymentHistoryScreen.component)}
        <Screen {api} {currentLang} {goSettings} {t} />
      {:else}
        <ScreenLoading screen={paymentHistoryScreen} {t} />
      {/if}
    {:else if screen === "security"}
      <SecurityScreen
        {api}
        authProviders={(appSettings.auth_providers || appSettings.authProviders || []) as string[]}
        {currentLang}
        {emailAuthEnabled}
        emailChangeEnabled={Boolean(appSettings.email_address_change_enabled ?? true)}
        {goSettings}
        {loginMethodLink}
        onrewardreceipt={(reward) => (openedLoginReward = reward)}
        {openSetPasswordDialog}
        {subscriptionReissueBusy}
        subscriptionReissueVisible={subscriptionReissueEnabled && Boolean(subscription?.active)}
        {openSubscriptionReissueDialog}
        {t}
        {telegramMiniAppContext}
        {user}
      />
    {:else if screen === "surveys"}
      {#if surveyScreen.component}
        {const Screen = $derived(surveyScreen.component)}
        <Screen
          {api}
          account={String(user?.id ?? "")}
          {t}
          {goHome}
          language={currentLang}
          onclosed={showSurveyClosed}
        />
      {:else}<ScreenLoading screen={surveyScreen} {t} />{/if}
    {:else if screen === "status"}
      {#if statusScreen.component}
        {const Screen = $derived(statusScreen.component)}
        <Screen
          {currentLang}
          {statusStore}
          goHome={activeTab === "settings" ? goSettings : goHome}
          {openExternalLink}
          {t}
        />
      {:else}
        <ScreenLoading screen={statusScreen} {t} />
      {/if}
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
  {#if openedLoginReward && openedLoginReward.status !== "available"}
    <RewardReceiptDialog
      title={t("wa_login_reward_receipt_title", {
        method: authProviderName(openedLoginReward.method, t),
      })}
      status={openedLoginReward.status}
      rewards={rewardTerms(openedLoginReward, t, currentLang)}
      {t}
      onclose={() => (openedLoginReward = null)}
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
