<script lang="ts">
  import InstallShortcut from "../InstallShortcut.svelte";
  import {
    lookInGeneral,
    screenCells,
    screenSpacingStyle,
    SETTINGS_REGISTRY,
    type ThemeScreenLayout,
  } from "$lib/webapp/screenLayout";
  import type { SettingsGroup } from "$lib/theme/screensComposition";
  import type { ComposedCell } from "$lib/theme/composition";
  import { innerWidth } from "svelte/reactivity/window";
  import ScreenComposition from "../ScreenComposition.svelte";
  import { onMount } from "svelte";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import {
    ArrowRight,
    FileText,
    Handshake,
    Megaphone,
    CreditCardCheck,
    ScanQrCode,
    Send,
    Server,
    Shield,
    UserRound,
    WalletCards,
  } from "$components/ui/icons.js";

  import Card from "$components/ui/card.svelte";
  import Spinner from "$components/ui/spinner.svelte";
  import { AttentionDot } from "$components/ui/index.js";
  import { LanguageSelect, ThemeSelect } from "$components/patterns/webapp/index.js";
  import AvatarImage from "$components/patterns/webapp/AvatarImage.svelte";
  import PromoActivationCard from "../PromoActivationCard.svelte";
  import TelegramNotificationsBanner from "../TelegramNotificationsBanner.svelte";
  import MenuButtonIcon from "../MenuButtonIcon.svelte";
  import type { FootDocument, FootLink } from "../settings/SettingsFoot.svelte";
  import { loadSettingsViews, type SettingsViews } from "../settings/loadViews";
  import QrLoginApprover from "../security/QrLoginApprover.svelte";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { shouldShowUserBalance } from "$lib/webapp/balanceUiPolicy.js";
  import {
    documentHref,
    hasInformationDocumentRole,
    settingsInformationDocuments,
  } from "$lib/webapp/informationPages.js";
  import { previewExamples, previewing } from "$lib/webapp/builderPreview.svelte";
  import PreviewExample from "../PreviewExample.svelte";
  import { getPublicDocumentsStore } from "$lib/webapp/context.js";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import { withRoutePrefix } from "$lib/webapp/routes.js";
  import type { LoginMethodLink } from "$lib/webapp/rewardPresentation";
  import type { ThemeEntry } from "$lib/webapp/themeStyle.js";
  import { THEME_PREFERENCE_DEFAULT, type ThemeOption } from "$lib/webapp/themePreference.js";
  import type {
    SubscriptionView,
    LanguageOption,
    BalanceView,
    MenuButtonView,
    OpenLinkAction,
    StringAction,
    Translate,
    UserProfile,
    VoidAction,
  } from "$lib/webapp/types.js";

  type Props = {
    routePrefix?: string;
    currentLang?: string;
    balance?: BalanceView;
    currentLanguageOption?: LanguageOption | null;
    emailAuthEnabled?: boolean;
    notificationPreferencesEnabled?: boolean;
    isAdmin?: boolean;
    languageBusy?: boolean;
    languageClickGuard?: boolean;
    languageClickGuardArmed?: boolean;
    languageMenuOpen?: boolean;
    languageOptions?: LanguageOption[];
    menuButtons?: MenuButtonView[];
    /** The theme's order of the groups (`layout.settings`); null for the core's. */
    settingsLayout?: ThemeScreenLayout["settings"];
    /** For the views of a theme (`layout.settings`): the state of what the rows open. */
    user?: UserProfile;
    authProviders?: string[];
    loginMethodLink?: LoginMethodLink;
    /** The theme drawn now and the accent of the shop, for the pictures of its schemes. */
    theme?: ThemeEntry | null;
    primaryColor?: string;
    subscription?: SubscriptionView;
    currentTariffName?: string;
    partnerSettingsVisible?: boolean;
    privacyPolicyUrl?: string;
    profileAvatarUrl?: string;
    profileAvatarFallbackUrl?: string;
    profileEmail?: string;
    profileTelegramId?: string;
    promoActivationVisible?: boolean;
    promoBusy?: boolean;
    promoCode?: string;
    promoFieldError?: string;
    promoIsError?: boolean;
    promoStatus?: string;
    qrLoginEnabled?: boolean;
    qrLoginSite?: string;
    serverStatusUrl?: string;
    serverStatusInternal?: boolean;
    supportUrl?: string;
    themeOptions?: ThemeOption[];
    themePreference?: string;
    themeSwitcherVisible?: boolean;
    telegramNotificationsNeedPrompt?: boolean;
    telegramNotificationsStartLink?: string;
    telegramNotificationsStatus?: string;
    telegramProfileName?: string;
    userAgreementUrl?: string;
    userLanguage?: string;
    showLogout?: boolean;
    hasUnlinkedIdentity?: boolean;
    openTelegramNotificationsBot?: VoidAction;
    logout?: VoidAction;
    openAdminPanel?: VoidAction;
    openBalanceTopup?: VoidAction;
    openPartner?: VoidAction;
    openExternalLink?: OpenLinkAction;
    openMenuButton?: (button: MenuButtonView) => void;
    openNotifications?: VoidAction;
    openPaymentHistory?: VoidAction;
    openSecurity?: VoidAction;
    openServerStatus?: VoidAction;
    applyPromo?: VoidAction;
    api?: ApiClient["api"];
    clearPromoFieldError?: VoidAction;
    setLanguageMenuOpen?: (open: boolean) => void;
    setPromoCode?: StringAction;
    setThemePreference?: StringAction;
    t?: Translate;
    updateAccountLanguage?: StringAction;
  };

  let {
    routePrefix = "",
    currentLang = "ru",
    balance = {} as BalanceView,
    currentLanguageOption = null,
    emailAuthEnabled = true,
    notificationPreferencesEnabled = true,
    isAdmin = false,
    languageBusy = false,
    languageClickGuard = false,
    languageClickGuardArmed = false,
    languageMenuOpen = $bindable(false),
    languageOptions = [],
    menuButtons = [],
    settingsLayout = null,
    user = {} as UserProfile,
    authProviders = [],
    loginMethodLink = undefined,
    theme = null,
    primaryColor = undefined,
    subscription = {},
    currentTariffName = "",
    partnerSettingsVisible = false,
    privacyPolicyUrl = "",
    profileAvatarUrl = "",
    profileAvatarFallbackUrl = "",
    profileEmail = "",
    profileTelegramId = "",
    promoActivationVisible = false,
    promoBusy = false,
    promoCode = "",
    promoFieldError = "",
    promoIsError = false,
    promoStatus = "",
    qrLoginEnabled = false,
    qrLoginSite = "",
    serverStatusUrl = "",
    serverStatusInternal = false,
    supportUrl = "",
    themeOptions = [],
    themePreference = THEME_PREFERENCE_DEFAULT,
    themeSwitcherVisible = false,
    telegramNotificationsNeedPrompt = false,
    telegramNotificationsStartLink = "",
    telegramNotificationsStatus = "unknown",
    telegramProfileName = "",
    userAgreementUrl = "",
    userLanguage = "",
    showLogout = true,
    hasUnlinkedIdentity = false,
    openTelegramNotificationsBot = () => {},
    logout = () => {},
    openAdminPanel = () => {},
    openBalanceTopup = () => {},
    openPartner = () => {},
    openExternalLink = () => {},
    openMenuButton = () => {},
    openNotifications = () => {},
    openPaymentHistory = () => {},
    openSecurity = () => {},
    openServerStatus = () => {},
    applyPromo = () => {},
    api = undefined,
    clearPromoFieldError = () => {},
    setLanguageMenuOpen = () => {},
    setPromoCode = () => {},
    setThemePreference = () => {},
    t = (key) => key,
    updateAccountLanguage = () => {},
  }: Props = $props();
  /** The theme editor's «Settings»: the groups this shop has nothing for stand as examples. */
  const codesShown = $derived(promoActivationVisible || previewExamples.on);
  const menuShown = $derived<Pick<MenuButtonView, "id" | "icon" | "label">[]>(
    menuButtons.length || !previewExamples.on
      ? menuButtons
      : [{ id: "example", icon: "Star", label: t("wa_preview_menu_button") }]
  );
  // A computer has the menu as a rail beside the content (webapp.css, 1024 px).
  const wide = $derived((innerWidth.current ?? 0) >= 1024);
  const listed = $derived(screenCells(settingsLayout, SETTINGS_REGISTRY, wide));
  /** The language and the mode are rows of the general group, as in the core. */
  const lookInCard = $derived(lookInGeneral(listed));
  const cells = $derived(lookInCard ? listed.filter((cell) => cell.type !== "look") : listed);
  /** Their mark for the editor's preview (webapp/preview) while they are in that card. */
  const lookMark = $derived(lookInCard && previewing.on ? "look" : undefined);
  /** A view of the theme's: every block but the codes, whose views come with the screen. */
  const ownView = (cell: ComposedCell<SettingsGroup>) =>
    cell.type !== "codes" && !["", "list", "card"].includes(cell.variant);
  let views = $state.raw<SettingsViews | null>(null);
  /** The code of the views did not come: the core's own are drawn. */
  let viewsFailed = $state(false);
  $effect(() => {
    if (views || !cells.some(ownView)) return;
    loadSettingsViews().then(
      (module) => (views = module),
      () => (viewsFailed = true)
    );
  });
  const profileCell = $derived(cells.find((cell) => cell.type === "profile"));
  /** A narrow profile on a computer: the banner stands over the blocks, not in its column. */
  const bannerOver = $derived(wide && cells[0]?.type === "profile" && cells[0].width < 6);
  /** The theme lists the groups; its spacing or place alone leaves them as the core has them. */
  const settingsArranged = $derived(
    Boolean(settingsLayout?.order.length || settingsLayout?.desktop?.order.length)
  );

  const showEmailAccount = $derived(emailAuthEnabled);
  let themeMenuOpen = $state(false);
  let qrApprover = $state<ReturnType<typeof QrLoginApprover>>();
  const publicDocumentsStore = getPublicDocumentsStore();
  const publicDocuments = $derived(publicDocumentsStore.documents);
  const settingsDocuments = $derived(settingsInformationDocuments(publicDocuments ?? []));
  const hasNativePrivacyPolicy = $derived(
    hasInformationDocumentRole(publicDocuments ?? [], "privacy_policy")
  );
  const hasNativeUserAgreement = $derived(
    hasInformationDocumentRole(publicDocuments ?? [], "user_agreement")
  );

  onMount(() => {
    void publicDocumentsStore.load();
  });

  const footLinks = $derived.by<FootLink[]>(() => [
    ...(partnerSettingsVisible
      ? [
          {
            id: "open-partner-program",
            label: t("wa_nav_partner"),
            icon: Handshake,
            onclick: openPartner,
          },
        ]
      : []),
    ...(supportUrl
      ? [
          {
            id: "open-support-link",
            label: withoutLeadingEmoji(t("menu_support_button")),
            icon: Send,
            onclick: () => openExternalLink(supportUrl),
          },
        ]
      : []),
    ...(serverStatusInternal || serverStatusUrl
      ? [
          {
            id: "open-server-status",
            label: t("wa_server_status_title", {}, "Server status"),
            icon: Server,
            onclick: openStatus,
          },
        ]
      : []),
  ]);
  const footDocuments = $derived.by<FootDocument[] | null>(() => {
    if (publicDocuments === null) return null;
    const own = settingsDocuments.map((document) => ({
      id: document.slug,
      title: document.title,
      href: withRoutePrefix(documentHref(document.slug), routePrefix),
    }));
    const links = [
      { url: hasNativeUserAgreement ? "" : userAgreementUrl, key: "wa_settings_user_agreement" },
      { url: hasNativePrivacyPolicy ? "" : privacyPolicyUrl, key: "wa_settings_privacy_policy" },
    ];
    return [
      ...own,
      ...links
        .filter(({ url }) => url)
        .map(({ url, key }) => ({
          id: key,
          title: t(key),
          onclick: () => openExternalLink(url),
        })),
    ];
  });

  function openStatus() {
    if (serverStatusInternal) openServerStatus();
    else openExternalLink(serverStatusUrl);
  }

  // The label is the admin-editable bot menu button ("💬 …"); the row already
  // has its own icon, so a leading emoji would be a second one.
  function withoutLeadingEmoji(label: string): string {
    return label.replace(/^\p{Extended_Pictographic}\uFE0F?\s*/u, "");
  }
</script>

<main class="content with-nav" style={screenSpacingStyle(settingsLayout?.spacing)}>
  {#snippet coreProfile()}
    <Card data-part="settings.profile" class="settings-profile">
      <div class="settings-avatar">
        <AvatarImage
          src={profileAvatarUrl}
          fallbackSrc={profileAvatarFallbackUrl}
          alt={t("wa_settings_avatar_alt")}
        >
          {#snippet placeholder()}
            <UserRound size={30} />
          {/snippet}
        </AvatarImage>
      </div>
      <div class="settings-profile-meta">
        <strong>{telegramProfileName}</strong>
        {#if showEmailAccount}
          <small>{profileEmail}</small>
        {/if}
        <small>{profileTelegramId}</small>
      </div>
      <!-- The row of a theme's screen on a computer: its other end. -->
      {#if subscription?.active && settingsArranged && wide}
        {#await import("../settings/SettingsProfileTariff.svelte") then { default: Tariff }}
          <Tariff {subscription} tariffName={currentTariffName} {t} />
        {/await}
      {/if}
      {#if shouldShowUserBalance(balance)}
        {#if balance.enabled}
          <button
            class="settings-profile-balance"
            type="button"
            onclick={openBalanceTopup}
            aria-label={t("wa_balance_topup_short", {}, "Top up")}
          >
            <WalletCards size={17} />
            <strong>{formatMoney(balance.amount, balance.currency)}</strong>
          </button>
        {:else}
          <div
            class="settings-profile-balance settings-profile-balance-readonly"
            aria-label={t("wa_balance_title", {}, "Balance")}
          >
            <WalletCards size={17} />
            <strong>{formatMoney(balance.amount, balance.currency)}</strong>
          </div>
        {/if}
      {/if}
    </Card>
  {/snippet}
  {#snippet profileGroup(cell: ComposedCell<SettingsGroup>)}
    <UserExtensionPoint target="user.settings.profile">
      {#if !ownView(cell) || viewsFailed}{@render coreProfile()}
      {:else if views}
        <views.SettingsProfile
          variant={cell.variant === "pass" ? "pass" : "line"}
          name={telegramProfileName}
          email={showEmailAccount ? String(user.email || "") : ""}
          telegram={profileTelegramId}
          avatar={profileAvatarUrl}
          avatarFallback={profileAvatarFallbackUrl}
          balance={shouldShowUserBalance(balance) ? balance : null}
          plan={views.planFact(subscription, currentLang)}
          tariffName={currentTariffName}
          ontopup={openBalanceTopup}
          {t}
        />
      {/if}
    </UserExtensionPoint>
  {/snippet}
  <!-- The banner and the admin's entry keep their place: on top, after the profile. -->
  {#snippet banner()}
    {#if telegramNotificationsNeedPrompt}
      <TelegramNotificationsBanner
        startLink={telegramNotificationsStartLink}
        status={telegramNotificationsStatus}
        onOpenBot={openTelegramNotificationsBot}
        {t}
      />
    {/if}
  {/snippet}
  {#snippet fixedGroup()}
    {#if !bannerOver}{@render banner()}{/if}
    {#if isAdmin}
      <div class="settings-admin-block">
        <div class="settings-divider" aria-hidden="true"></div>
        <button
          data-webapp-action="open-admin-panel"
          data-part="list.row"
          class="settings-row settings-row-admin"
          type="button"
          onclick={openAdminPanel}
        >
          <Shield size={21} />
          <span>
            <strong>{t("wa_settings_admin_panel", {}, "Admin panel")}</strong>
            <small>{t("wa_settings_admin_panel_hint", {}, "Manage the app")}</small>
          </span>
          <ArrowRight size={17} />
        </button>
      </div>
    {/if}
  {/snippet}
  {#snippet coreAccount()}
    <div
      class="settings-links-block settings-group"
      data-part="settings.group"
      data-part-base="card"
    >
      <button
        data-webapp-action="open-payment-history"
        data-part="list.row"
        class="settings-row settings-row-payments"
        type="button"
        onclick={openPaymentHistory}
      >
        <CreditCardCheck size={21} />
        <span>
          <strong>{t("wa_payment_history_title")}</strong>
          <small>{t("wa_payment_history_hint")}</small>
        </span>
        <ArrowRight size={17} />
      </button>
      {#if qrLoginEnabled && api}
        <button
          data-webapp-action="scan-qr-login"
          data-part="list.row"
          class="settings-row settings-row-qr-login"
          type="button"
          onclick={() => qrApprover?.scan()}
        >
          <ScanQrCode size={21} />
          <span>
            <strong>{t("wa_settings_qr_login_scan")}</strong>
            <small
              >{qrLoginSite
                ? t("wa_settings_qr_login_scan_hint_site", { site: qrLoginSite })
                : t("wa_settings_qr_login_scan_hint")}</small
            >
          </span>
          <ArrowRight size={17} />
        </button>
      {/if}
      <InstallShortcut {t} />
      {#if notificationPreferencesEnabled}
        <button
          data-webapp-action="open-notifications"
          data-part="list.row"
          class="settings-row settings-row-notifications"
          type="button"
          onclick={openNotifications}
        >
          <Megaphone size={21} />
          <span>
            <strong>{t("wa_notification_preferences_title", {}, "Notifications")}</strong>
            <small
              >{t(
                "wa_notification_preferences_hint",
                {},
                "Choose separately what may be sent to your email and Telegram."
              )}</small
            >
          </span>
          <ArrowRight size={17} />
        </button>
      {/if}
      <button
        data-webapp-action="open-security"
        data-part="list.row"
        class="settings-row settings-row-security attention-wrap"
        type="button"
        onclick={openSecurity}
      >
        {#if hasUnlinkedIdentity}<AttentionDot />{/if}
        <Shield size={21} />
        <span>
          <strong>{t("wa_security_title", {}, "Security")}</strong>
          <small>{t("wa_security_hint", {}, "Manage how you sign in and recover access")}</small>
        </span>
        <ArrowRight size={17} />
      </button>
    </div>
  {/snippet}
  {#snippet accountGroup(cell: ComposedCell<SettingsGroup>)}
    {#if !ownView(cell) || viewsFailed}{@render coreAccount()}
    {:else if views}
      <views.SettingsAccount
        variant={cell.variant === "panel" || cell.variant === "values" ? cell.variant : "channels"}
        {api}
        {user}
        {authProviders}
        {emailAuthEnabled}
        notificationsEnabled={notificationPreferencesEnabled}
        attention={hasUnlinkedIdentity}
        plan={views.planFact(subscription, currentLang)}
        planSaid={profileCell?.variant === "pass"}
        language={currentLang}
        {loginMethodLink}
        go={{
          payments: openPaymentHistory,
          security: openSecurity,
          notifications: openNotifications,
          scan: qrLoginEnabled && api ? () => qrApprover?.scan() : null,
        }}
        {t}
      />
    {/if}
  {/snippet}
  {#snippet codesGroup(variant: string)}
    <UserExtensionPoint target="user.settings.codes">
      {#if codesShown}
        <PromoActivationCard
          example={!promoActivationVisible}
          view={variant}
          {promoCode}
          {promoFieldError}
          {promoBusy}
          {promoIsError}
          {promoStatus}
          {applyPromo}
          {setPromoCode}
          {clearPromoFieldError}
          {t}
        />
      {/if}
    </UserExtensionPoint>
  {/snippet}
  {#snippet coreLook()}
    <LanguageSelect
      bind:open={languageMenuOpen}
      value={currentLang}
      currentOption={currentLanguageOption}
      {userLanguage}
      options={languageOptions}
      disabled={languageBusy}
      clickGuard={languageClickGuard}
      clickGuardArmed={languageClickGuardArmed}
      closeLabel={t("wa_close")}
      label={t("wa_settings_language")}
      mark={lookMark}
      onOpenChange={setLanguageMenuOpen}
      onValueChange={updateAccountLanguage}
    />
    {#if themeSwitcherVisible}
      <ThemeSelect
        bind:open={themeMenuOpen}
        value={themePreference}
        options={themeOptions}
        label={t("wa_settings_theme")}
        onValueChange={setThemePreference}
      />
    {/if}
  {/snippet}
  {#snippet coreGeneral()}
    <div
      class={["settings-list settings-group", { "settings-list--language-open": languageMenuOpen }]}
      data-part="settings.group"
      data-part-base="card"
    >
      {#if partnerSettingsVisible}
        <button
          data-webapp-action="open-partner-program"
          data-part="list.row"
          class="settings-row settings-row-partner"
          type="button"
          onclick={openPartner}
        >
          <Handshake size={21} />
          <span>
            <strong>{t("wa_nav_partner")}</strong>
            <small>{t("wa_partner_program_kicker")}</small>
          </span>
          <ArrowRight size={17} />
        </button>
      {/if}
      {#if lookInCard}{@render coreLook()}{/if}
      {#if publicDocuments === null}
        <div
          data-part="list.row"
          class="settings-row settings-documents-loading"
          role="status"
          aria-busy="true"
        >
          <Spinner />
          <span><strong>{t("wa_loading")}</strong></span>
        </div>
      {:else}
        {#each settingsDocuments as document (document.slug)}
          <a
            data-part="list.row"
            class="settings-row settings-row-policy"
            href={withRoutePrefix(documentHref(document.slug), routePrefix)}
          >
            {#if document.role === "privacy_policy"}
              <Shield size={21} />
            {:else}
              <FileText size={21} />
            {/if}
            <span><strong>{document.title}</strong></span>
            <ArrowRight size={17} />
          </a>
        {/each}
        {#if userAgreementUrl && !hasNativeUserAgreement}
          <button
            data-part="list.row"
            class="settings-row settings-row-policy"
            type="button"
            onclick={() => openExternalLink(userAgreementUrl)}
          >
            <FileText size={21} />
            <span><strong>{t("wa_settings_user_agreement")}</strong></span>
            <ArrowRight size={17} />
          </button>
        {/if}
        {#if privacyPolicyUrl && !hasNativePrivacyPolicy}
          <button
            data-part="list.row"
            class="settings-row settings-row-policy"
            type="button"
            onclick={() => openExternalLink(privacyPolicyUrl)}
          >
            <Shield size={21} />
            <span><strong>{t("wa_settings_privacy_policy")}</strong></span>
            <ArrowRight size={17} />
          </button>
        {/if}
      {/if}
      {#if serverStatusInternal || serverStatusUrl}
        <button
          data-part="list.row"
          class="settings-row settings-row-status"
          type="button"
          onclick={openStatus}
        >
          <Server size={21} />
          <span><strong>{t("wa_server_status_title", {}, "Server status")}</strong></span>
          <ArrowRight size={17} />
        </button>
      {/if}
      {#if supportUrl}
        <button
          data-part="list.row"
          class="settings-row settings-row-support"
          type="button"
          onclick={() => openExternalLink(supportUrl)}
        >
          <Send size={21} />
          <span><strong>{withoutLeadingEmoji(t("menu_support_button"))}</strong></span>
          <ArrowRight size={17} />
        </button>
      {/if}
      {#if showLogout}
        <button
          data-part="list.row"
          class="settings-row settings-row-logout"
          type="button"
          onclick={logout}
        >
          <UserRound size={21} />
          <span><strong>{t("wa_logout")}</strong><small>{t("wa_end_session")}</small></span>
          <ArrowRight size={17} />
        </button>
      {/if}
    </div>
  {/snippet}
  {#snippet generalGroup(cell: ComposedCell<SettingsGroup>)}
    {#if !ownView(cell) || viewsFailed}{@render coreGeneral()}
    {:else if views}
      <views.SettingsFoot
        links={footLinks}
        documents={footDocuments}
        onlogout={showLogout ? logout : null}
        {t}
      />
    {/if}
  {/snippet}
  {#snippet lookGroup(cell: ComposedCell<SettingsGroup>)}
    {#if !ownView(cell) || viewsFailed}
      <div
        class={[
          "settings-list settings-group",
          { "settings-list--language-open": languageMenuOpen },
        ]}
        data-part="settings.group"
        data-part-base="card"
      >
        {@render coreLook()}
      </div>
    {:else if views}
      <views.SettingsLook
        variant={cell.variant === "scenes" ? "scenes" : "switches"}
        {theme}
        primary={primaryColor}
        {themeOptions}
        {themePreference}
        {themeSwitcherVisible}
        {setThemePreference}
        language={currentLang}
        {languageOptions}
        {currentLanguageOption}
        {userLanguage}
        {languageBusy}
        {languageClickGuard}
        {languageClickGuardArmed}
        bind:languageMenuOpen
        {setLanguageMenuOpen}
        {updateAccountLanguage}
        {t}
      />
    {/if}
  {/snippet}
  {#snippet coreMenu()}
    {#if menuShown.length}
      <div
        class="settings-list settings-menu-buttons settings-group"
        data-part="settings.group"
        data-part-base="card"
      >
        {#each menuShown as button (button.id)}
          <button
            data-webapp-action={`menu-button-${button.id}`}
            data-part="list.row"
            class="settings-row settings-row-menu-button"
            type="button"
            onclick={() => menuButtons.length && openMenuButton(button as MenuButtonView)}
          >
            <MenuButtonIcon icon={String(button.icon || "")} />
            <span
              ><strong
                >{button.label}{#if !menuButtons.length}<PreviewExample {t} />{/if}</strong
              ></span
            >
            <ArrowRight size={17} />
          </button>
        {/each}
      </div>
    {/if}
  {/snippet}
  {#snippet menuGroup(cell: ComposedCell<SettingsGroup>)}
    {#if !ownView(cell) || viewsFailed}{@render coreMenu()}
    {:else if views && menuShown.length}
      <views.SettingsMenu
        variant={cell.variant === "chips" ? "chips" : "showcase"}
        buttons={menuShown}
        example={!menuButtons.length}
        onopen={(button) => menuButtons.length && openMenuButton(button as MenuButtonView)}
        {t}
      />
    {/if}
  {/snippet}
  <!-- The theme's arrangement of the groups (layout.settings); the core's without one. -->
  {#snippet group(cell: ComposedCell<SettingsGroup>)}
    {const index = $derived(cells.indexOf(cell))}
    {#if index === 0 && cell.type !== "profile"}{@render fixedGroup()}{/if}
    {#if cell.type === "profile"}{@render profileGroup(cell)}
      {#if index === 0}{@render fixedGroup()}{/if}
    {:else if cell.type === "account"}{@render accountGroup(cell)}
    {:else if cell.type === "codes"}{@render codesGroup(cell.variant)}
    {:else if cell.type === "general"}{@render generalGroup(cell)}
    {:else if cell.type === "look"}{@render lookGroup(cell)}
    {:else}{@render menuGroup(cell)}{/if}
  {/snippet}
  {#if bannerOver}{@render banner()}{/if}
  {#if qrLoginEnabled && api}
    <QrLoginApprover bind:this={qrApprover} {api} {t} site={qrLoginSite} />
  {/if}
  <ScreenComposition
    {cells}
    composed={Boolean(settingsLayout)}
    block={group}
    data-screen="settings"
    data-align={settingsLayout?.align || undefined}
    joined={settingsLayout?.spacing.gap === 0}
  />
</main>

<style>
  .settings-profile-balance {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 7px;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner);
    color: var(--text);
    text-align: right;
    background: var(--role-surface-sunken, var(--panel-2));
    cursor: pointer;
    transition:
      border-color 0.18s ease,
      background 0.18s ease;
  }
  .settings-profile-balance:hover {
    border-color: color-mix(in srgb, var(--text) 22%, var(--border));
    background: color-mix(in srgb, var(--text) 5%, var(--role-surface-sunken, var(--panel-2)));
  }
  .settings-profile-balance-readonly {
    cursor: default;
  }
  .settings-profile-balance-readonly:hover {
    border-color: var(--border);
    background: var(--role-surface-sunken, var(--panel-2));
  }
  .settings-profile-balance :global(svg) {
    color: var(--muted);
  }
  .settings-profile-balance strong {
    color: var(--text);
    font-size: 13px;
  }
  @media (max-width: 460px) {
    .settings-profile-balance {
      padding: 7px 8px;
    }
    .settings-profile-balance :global(svg) {
      display: none;
    }
    .settings-profile-meta {
      min-width: 0;
    }
    .settings-profile-meta strong,
    .settings-profile-meta small {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
  }
</style>
