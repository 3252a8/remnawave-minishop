<script lang="ts">
  import { ArrowLeft, Check, ChevronsUpDown, Globe2, Menu, X } from "$components/ui/icons.js";
  import SectionSkeleton from "$components/patterns/SectionSkeleton.svelte";
  import { handleDialogFocusTrap } from "$lib/components/dialogFocusTrap.js";
  import { onDestroy, onMount, tick } from "svelte";
  import {
    provideAdminComposition,
    type AdminCompositionContext,
  } from "./sections/compositionContext";
  import { MediaQuery } from "svelte/reactivity";
  import { prefersReducedMotion } from "svelte/motion";
  import { fade } from "svelte/transition";
  import { Select } from "$components/ui/primitives.js";
  import { ScrollArea } from "$components/ui/index.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { settingsScreenKey, settingsScreenOfPath } from "$lib/admin/settingsScreens";
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import AdminHeaderActions from "./AdminHeaderActions.svelte";
  import AdminLazyModals from "./AdminLazyModals.svelte";
  import { getUsersStore } from "$lib/admin/context";
  import AdminSectionTabs from "./AdminSectionTabs.svelte";
  import AdminSidebarNav from "./AdminSidebarNav.svelte";
  import ConfigAlertsBanner from "./ConfigAlertsBanner.svelte";
  import CoreUpdateBanner from "./CoreUpdateBanner.svelte";
  import { loadDynamicComponent, type DynamicComponent } from "./adminLazyComponents";
  import { standsInSettings, type SettingsMenuGroup } from "./settingsMenu";
  import type { AdminSectionDescriptor } from "./sections/registry";
  import type UserDetailPage from "./sections/UserDetailPage.svelte";
  import { ADMIN_SECTIONS } from "./sections/registry";
  import { adminExtensionRevision } from "./sections/extensionRegistry";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";
  import type { TranslationsSavedPayload } from "$lib/admin/stores/translationsStore";
  import type { AdminUser } from "$lib/admin/stores/usersStore";
  import type {
    UsersAdvancedFilters,
    UsersFilter,
    UsersRouteFilters,
    UsersTariffFilter,
  } from "$lib/admin/usersRouteFilters";
  import type { AdminApi } from "./adminStores.js";
  import { lockPageScroll } from "$lib/webapp/scrollLock.js";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type SettingsPath = string[];
  type LanguageOption = { value: string; label: string; flag?: string };
  type LanguageChangeMeta = { section: "admin"; adminSection: string };
  type SectionMeta = { title: string; subtitle: string };
  type NavGroup = {
    id: string;
    order: number;
    label: string;
    items: Array<AdminSectionDescriptor & { label: string }>;
  };
  type DateFormatter = (value: unknown) => string;
  type MoneyFormatter = (value: unknown, currency?: string | null) => string;
  type BadgeVariant = "success" | "danger" | "warning" | "muted";
  type SupportStoreBridge = {
    stats?: { total_unread_admin?: number | null; partner_attention_total?: number | null } | null;
  };
  type AdsStoreBridge = { setCreateOpen: (open: boolean) => void };
  type DocumentsStoreBridge = { openCreateDocument: () => void };
  type PromosStoreBridge = { setCreateOpen: (open: boolean) => void };
  type SettingsStoreBridge = {
    saveSettings: (callback: (payload: SettingsSavedPayload) => void | Promise<void>) => unknown;
  };
  type TranslationsStoreBridge = {
    saveTranslations: (
      callback: (payload: TranslationsSavedPayload) => void | Promise<void>
    ) => unknown;
  };
  type StatsStoreBridge = { triggerSync: () => unknown };

  let {
    api,
    active,
    activeSectionComponent,
    activeSectionLoading,
    availableFeatures,
    adsStore,
    appFaviconUrl,
    appFaviconUseCustom,
    appRepositoryUrl,
    appVersion,
    at,
    brand,
    brandTitle,
    currentLang,
    documentsStore,
    dirtyCount,
    fmtDate,
    fmtDateShort,
    fmtMoney,
    featureAvailable,
    featuresResolved,
    initialTicketId,
    languageBusy,
    languageOptions,
    meta,
    NAV_GROUPS,
    onClose,
    onCloseUser,
    onCloseUpdater,
    onOpenUpdater,
    onExportPayments,
    onLanguageChange,
    onOpenPaymentUserCard,
    onOpenPaymentPromoCard,
    onOpenPartnerCard,
    onOpenPaymentCard,
    onOpenSettingsPath,
    onOpenUserCard,
    onOpenUsersFilter,
    onUsersFiltersChange,
    onSaveSettings,
    onSaveTranslations,
    onSetActive,
    onSettingsPathChange,
    openTelegramProfileLink,
    paymentStatusVariant,
    panelStatusBadge,
    promosStore,
    resolvedAvatarUrl,
    routePrefix,
    settingsMenu,
    settingsPath,
    settingsSaving,
    settingsStore,
    sidebarOpen = $bindable(false),
    statsStore,
    supportStore,
    syncBusy,
    updaterOpen,
    translationsDirtyCount,
    translationsSaving,
    translationsStore,
    trafficLeftLabel,
    trafficOfLabel,
    trafficPercentValue,
    userDisplayName,
    userInitials,
    userSecondaryName,
    userTelegramProfileLink,
    userTelegramProfileLinkKind,
    warmSectionComponent,
    t,
  }: {
    api: AdminApi;
    active: string;
    activeSectionComponent: DynamicComponent | null;
    activeSectionLoading: boolean;
    availableFeatures: readonly string[];
    adsStore: AdsStoreBridge;
    appFaviconUrl: string;
    appFaviconUseCustom: boolean;
    appRepositoryUrl: string;
    appVersion: string;
    at: TranslateFn;
    brand: Record<string, unknown>;
    brandTitle: string;
    currentLang: string;
    documentsStore: DocumentsStoreBridge;
    dirtyCount: number;
    fmtDate: DateFormatter;
    fmtDateShort: DateFormatter;
    fmtMoney: MoneyFormatter;
    featureAvailable: boolean;
    featuresResolved: boolean;
    initialTicketId: number | null;
    languageBusy: boolean;
    languageOptions: LanguageOption[];
    meta: SectionMeta;
    NAV_GROUPS: NavGroup[];
    onClose: () => void;
    onCloseUser: () => void;
    onCloseUpdater: () => void;
    onOpenUpdater: (event: MouseEvent) => void;
    onExportPayments: () => void;
    onLanguageChange: (value: string, meta: LanguageChangeMeta) => void;
    onOpenPaymentUserCard: (userId: unknown) => void;
    onOpenPaymentPromoCard: (promoId: number) => void;
    onOpenPartnerCard: (partnerId: string) => void;
    onOpenPaymentCard: (paymentId: number) => void;
    onOpenSettingsPath: (path?: unknown) => void;
    onOpenUserCard: (userId: unknown) => void;
    onOpenUsersFilter: (
      filter: UsersFilter,
      tariffFilter?: UsersTariffFilter,
      advancedFilters?: UsersAdvancedFilters
    ) => void;
    onUsersFiltersChange: (filters: UsersRouteFilters) => void;
    onSaveSettings: (payload: SettingsSavedPayload) => void | Promise<void>;
    onSaveTranslations: (payload: TranslationsSavedPayload) => void | Promise<void>;
    onSetActive: (id: string) => void;
    onSettingsPathChange: (path: SettingsPath) => void;
    openTelegramProfileLink: (url: string) => boolean;
    paymentStatusVariant: (status: unknown) => BadgeVariant;
    panelStatusBadge: (user: AdminUser | null | undefined) => {
      label: string;
      variant: BadgeVariant;
    };
    promosStore: PromosStoreBridge;
    resolvedAvatarUrl: (user: AdminUser | null | undefined) => string;
    routePrefix: string;
    settingsMenu: SettingsMenuGroup[];
    settingsPath: SettingsPath;
    settingsSaving: boolean;
    settingsStore: SettingsStoreBridge;
    sidebarOpen: boolean;
    statsStore: StatsStoreBridge;
    supportStore: SupportStoreBridge;
    syncBusy: boolean;
    updaterOpen: boolean;
    translationsDirtyCount: number;
    translationsSaving: boolean;
    translationsStore: TranslationsStoreBridge;
    trafficLeftLabel: (used: unknown, limit: unknown) => string;
    trafficOfLabel: (used: unknown, limit: unknown) => string;
    trafficPercentValue: (left: unknown, total: unknown) => number;
    userDisplayName: (user: AdminUser | null | undefined) => string;
    userInitials: (user: AdminUser | null | undefined) => string;
    userSecondaryName: (user: AdminUser | null | undefined) => string;
    userTelegramProfileLink: (user: AdminUser | null | undefined) => string;
    userTelegramProfileLinkKind: (user: AdminUser | null | undefined) => string;
    warmSectionComponent: (section: AdminSectionDescriptor) => void;
    t: TranslateFn;
  } = $props();

  const usersStore = getUsersStore();
  let UserDetailPageComponent = $state.raw<typeof UserDetailPage | null>(null);
  $effect(() => {
    if (usersStore.openedUser) {
      loadDynamicComponent(
        UserDetailPageComponent,
        () => import("./sections/UserDetailPage.svelte"),
        (component) => (UserDetailPageComponent = component)
      );
    }
  });

  const compactQuery = new MediaQuery("max-width: 720px", false);
  const isCompact = $derived(compactQuery.current);
  let adminLanguageMenuOpen = $state(false);
  let adminLanguageClickGuard = $state(false);
  let adminLanguageClickGuardArmed = $state(false);
  let adminLanguageClickGuardTimer: ReturnType<typeof window.setTimeout> | null = null;
  let adminLanguageClickGuardArmTimer: ReturnType<typeof window.setTimeout> | null = null;
  const adminLanguageGuardActive = $derived(
    isCompact && (adminLanguageMenuOpen || adminLanguageClickGuard)
  );
  const currentLanguageOption = $derived(
    languageOptions.find((option) => option.value === currentLang) || languageOptions[0]
  );

  function sectionFade() {
    return { duration: prefersReducedMotion.current ? 0 : 200 };
  }

  function sidebarBackdropFade() {
    return { duration: prefersReducedMotion.current ? 0 : 180 };
  }

  function changeLanguage(value: string): void {
    adminLanguageMenuOpen = false;
    clearAdminLanguageClickGuard();
    onLanguageChange(value, { section: "admin", adminSection: active });
  }

  function clearAdminLanguageClickGuard(): void {
    if (adminLanguageClickGuardTimer) {
      window.clearTimeout(adminLanguageClickGuardTimer);
      adminLanguageClickGuardTimer = null;
    }
    if (adminLanguageClickGuardArmTimer) {
      window.clearTimeout(adminLanguageClickGuardArmTimer);
      adminLanguageClickGuardArmTimer = null;
    }
    adminLanguageClickGuard = false;
    adminLanguageClickGuardArmed = false;
  }

  function setAdminLanguageMenuOpen(open: boolean): void {
    adminLanguageMenuOpen = Boolean(open);
    clearAdminLanguageClickGuard();
    if (!isCompact) return;
    if (adminLanguageMenuOpen) {
      adminLanguageClickGuard = true;
      adminLanguageClickGuardArmTimer = window.setTimeout(() => {
        adminLanguageClickGuardArmed = true;
        adminLanguageClickGuardArmTimer = null;
      }, 220);
      return;
    }
    adminLanguageClickGuard = true;
    adminLanguageClickGuardArmed = false;
    adminLanguageClickGuardTimer = window.setTimeout(() => {
      adminLanguageClickGuard = false;
      adminLanguageClickGuardTimer = null;
    }, 260);
  }

  function closeAdminLanguageFromGuard(event: MouseEvent | PointerEvent): void {
    event.preventDefault();
    event.stopPropagation();
    if (adminLanguageClickGuardArmed) setAdminLanguageMenuOpen(false);
  }

  const drawer = new MediaQuery("max-width: 1023px", false);
  let sidebar: HTMLElement;
  let menuButton = $state<HTMLButtonElement>();

  $effect(() => {
    if (!sidebarOpen) return;
    if (!drawer.current) {
      sidebarOpen = false;
      return;
    }
    const unlock = lockPageScroll();
    const current = sidebar.querySelector<HTMLElement>('[aria-current="page"]');
    (current ?? sidebar.querySelector("button"))?.focus();
    function onKeydown(event: KeyboardEvent) {
      handleDialogFocusTrap(event, sidebar, () => (sidebarOpen = false));
    }
    sidebar.addEventListener("keydown", onKeydown);
    return () => {
      sidebar.removeEventListener("keydown", onKeydown);
      unlock();
      menuButton?.focus({ preventScroll: true });
    };
  });

  onDestroy(() => {
    clearAdminLanguageClickGuard();
  });

  const partnerAttentionPreviewMode =
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).has("partner_admin_scenario");
  let previewAttentionCount = $state(0);
  const partnerAttentionCount = $derived(
    partnerAttentionPreviewMode
      ? previewAttentionCount
      : supportStore.stats?.partner_attention_total || 0
  );

  onMount(() => {
    if (partnerAttentionPreviewMode) {
      // Keep scenario fixtures out of the production admin download.
      void import("$lib/admin/previewMock/partnerProgram.js").then(
        ({ pendingApplicationCount, openWithdrawalCount }) => {
          previewAttentionCount = pendingApplicationCount + openWithdrawalCount;
        }
      );
    }
  });
  const composition: AdminCompositionContext = {
    get at() {
      return at;
    },
    get currentLang() {
      return currentLang;
    },
    get routePrefix() {
      return routePrefix;
    },
    get availableFeatures() {
      return availableFeatures;
    },
    get featuresResolved() {
      return featuresResolved;
    },
    get featureAvailable() {
      return featureAvailable;
    },
    get onNavigateSection() {
      return onSetActive;
    },
    get onOpenUserCard() {
      return onOpenUserCard;
    },
    get context() {
      return { sectionId: active };
    },
  };
  provideAdminComposition(composition);
  const currentSection = $derived.by(() => {
    void $adminExtensionRevision;
    return ADMIN_SECTIONS.find((section) => section.id === active);
  });
  const sectionKey = $derived(active + ":" + (currentSection?.runtimeEntry ?? ""));
  // The tabs of one section stay in place while the page under them changes.
  const stageKey = $derived(currentSection?.tabOf ? `${currentSection.tabOf}:` : sectionKey);

  // The settings take the whole panel: their menu stands in the sidebar and the page's header
  // names the open screen. Where the sidebar is a drawer, each screen leads back to the
  // overview, which lists them all.
  const inSettings = $derived(active === "settings" || standsInSettings(currentSection));
  async function backToOverview(): Promise<void> {
    onOpenSettingsPath([]);
    await tick();
    menuButton?.focus({ preventScroll: true });
  }
  // Another section starts from its top, wherever the former one was left.
  let main = $state<HTMLElement>();
  $effect(() => {
    void sectionKey;
    main?.scrollTo({ top: 0 });
  });
  const settingsScreen = $derived(
    active === "settings" ? settingsScreenOfPath(settingsPath) : undefined
  );
  const settingsBack = $derived(
    drawer.current && inSettings && (active !== "settings" || settingsPath.length > 0)
  );
  const header = $derived<SectionMeta>(
    settingsScreen
      ? {
          title: at(settingsScreenKey(settingsScreen)),
          subtitle: at(`${settingsScreenKey(settingsScreen)}_hint`),
        }
      : meta
  );
</script>

<div
  class={[
    "admin-screen-wrap",
    { "is-sidebar-open": sidebarOpen, "is-admin-language-open": adminLanguageGuardActive },
  ]}
>
  {#if sidebarOpen}
    <button
      type="button"
      class="admin-sidebar-backdrop"
      tabindex="-1"
      aria-label={at("close_menu", {}, "Close menu")}
      in:fade={sidebarBackdropFade()}
      out:fade={sidebarBackdropFade()}
      onclick={() => (sidebarOpen = false)}
    ></button>
  {/if}
  {#if adminLanguageGuardActive}
    <button
      class={[
        "language-select-guard",
        { "language-select-guard--armed": adminLanguageClickGuardArmed },
      ]}
      type="button"
      aria-label={t("wa_close", {}, at("close", {}, "Close"))}
      onpointerdown={closeAdminLanguageFromGuard}
      onclick={closeAdminLanguageFromGuard}
    ></button>
  {/if}
  <aside
    bind:this={sidebar}
    class="admin-sidebar"
    inert={drawer.current && !sidebarOpen}
    aria-label={at("sidebar_navigation", {}, "Admin navigation")}
  >
    <ScrollArea class="admin-sidebar-scroll" maxHeight="none">
      <div class="admin-sidebar-body">
        <div class="admin-sidebar-brand">
          <BrandMark
            class="admin-brand-mark"
            {brand}
            logoUrl={appFaviconUseCustom ? appFaviconUrl : ""}
          />
          <div>
            <strong class="admin-brand-title">{brandTitle}</strong>
            <small>{at("panel_title", {}, "Admin Panel")}</small>
          </div>
          {#if drawer.current}
            <AdminButton
              size="icon"
              aria-label={at("close_menu")}
              onclick={() => (sidebarOpen = false)}
            >
              <X size={18} />
            </AdminButton>
          {/if}
        </div>
        <AdminSidebarNav
          {at}
          active={currentSection?.tabOf ?? active}
          inSettings={inSettings && !drawer.current}
          {settingsPath}
          groups={NAV_GROUPS}
          menu={settingsMenu}
          badges={{
            support: supportStore.stats?.total_unread_admin,
            partners: partnerAttentionCount,
          }}
          {onClose}
          {onSetActive}
          {onOpenSettingsPath}
          {warmSectionComponent}
        />

        <div class="admin-sidebar-footer">
          {#if languageOptions.length}
            <div class="admin-language-switch">
              <Globe2 size={16} />
              <Select.Root
                type="single"
                bind:open={adminLanguageMenuOpen}
                value={currentLang}
                items={languageOptions}
                disabled={languageBusy}
                onOpenChange={setAdminLanguageMenuOpen}
                onValueChange={changeLanguage}
              >
                <Select.Trigger
                  class="admin-language-trigger"
                  aria-label={t("wa_settings_language", {}, at("language", {}, "Language"))}
                >
                  <span>
                    <strong>{t("wa_settings_language", {}, at("language", {}, "Language"))}</strong>
                    <small>
                      <span class="emoji-flag" aria-hidden="true"
                        >{currentLanguageOption?.flag || "🏳️"}</span
                      >
                      {currentLanguageOption?.label || currentLang}
                    </small>
                  </span>
                  <ChevronsUpDown size={14} />
                </Select.Trigger>
                <Select.Content
                  class="language-select-content"
                  side="top"
                  align="start"
                  sideOffset={8}
                >
                  <Select.Viewport class="language-select-viewport">
                    {#each languageOptions as option (option.value)}
                      <Select.Item
                        value={option.value}
                        label={option.label}
                        class="language-select-item"
                      >
                        <span class="language-select-item-main">
                          <span class="emoji-flag" aria-hidden="true">{option.flag}</span>
                          <span>{option.label}</span>
                        </span>
                        <Check size={15} class="language-select-item-check" />
                      </Select.Item>
                    {/each}
                  </Select.Viewport>
                </Select.Content>
              </Select.Root>
            </div>
          {/if}
          <a
            class="admin-version-link"
            tabindex="0"
            href={appRepositoryUrl}
            target="_blank"
            rel="noopener noreferrer"
            title="Documentation"
          >
            <span>remnawave-minishop</span>
            <span>{appVersion || "dev+local"}</span>
          </a>
        </div>
      </div>
    </ScrollArea>
  </aside>

  <section class="admin-content" inert={drawer.current && sidebarOpen} data-scroll-container>
    <header class={["admin-header", { "is-user-detail": Boolean(usersStore.openedUser) }]}>
      <div style="display:flex; align-items:center; gap:12px; min-width:0;">
        {#if settingsBack && !usersStore.openedUser}
          <AdminButton
            size="icon"
            class="admin-header-back"
            data-admin-action="back-to-settings"
            aria-label={at("settings_all_screens")}
            title={at("settings_all_screens")}
            onclick={backToOverview}
          >
            <ArrowLeft size={18} />
          </AdminButton>
        {:else}
          <button
            type="button"
            bind:this={menuButton}
            class="admin-mobile-toggle"
            aria-expanded={sidebarOpen}
            onclick={() => (sidebarOpen = !sidebarOpen)}
            aria-label={at("menu", {}, "Menu")}
          >
            <Menu size={18} />
          </button>
        {/if}
        {#if usersStore.openedUser}
          <AdminButton
            variant="ghost"
            size="sm"
            data-admin-action="back-from-user"
            onclick={onCloseUser}
          >
            <ArrowLeft size={16} />{at("user_back", {}, "Back to previous section")}
          </AdminButton>
        {:else}
          <div class="admin-header-title">
            <div class="admin-header-title-line">
              <h2>{header.title}</h2>
            </div>
            {#if header.subtitle}<small>{header.subtitle}</small>{/if}
          </div>
        {/if}
      </div>
      {#if !usersStore.openedUser}
        <AdminHeaderActions
          {active}
          {at}
          {dirtyCount}
          {settingsSaving}
          {syncBusy}
          {translationsDirtyCount}
          {translationsSaving}
          onCreateAd={() => adsStore.setCreateOpen(true)}
          onCreateCode={() => promosStore.setCreateOpen(true)}
          onCreateDocument={documentsStore.openCreateDocument}
          {onExportPayments}
          {onOpenUpdater}
          onSaveSettings={() => settingsStore.saveSettings(onSaveSettings)}
          onSaveTranslations={() => translationsStore.saveTranslations(onSaveTranslations)}
          onSyncStats={statsStore.triggerSync}
        />
      {/if}
    </header>

    <!-- The panel scrolls here, not on the document, so overlays freeze it by
         this marker (see lib/webapp/scrollLock.ts). -->
    <main bind:this={main} class="admin-main" data-scroll-container>
      {#if usersStore.openedUser}
        {#if UserDetailPageComponent}
          <UserDetailPageComponent
            {at}
            {fmtDate}
            {fmtDateShort}
            {fmtMoney}
            {resolvedAvatarUrl}
            {userDisplayName}
            {userSecondaryName}
            {userInitials}
            {userTelegramProfileLink}
            {userTelegramProfileLinkKind}
            {openTelegramProfileLink}
            {paymentStatusVariant}
            {onOpenPaymentCard}
            {onOpenPartnerCard}
            {trafficPercentValue}
            {trafficLeftLabel}
            {trafficOfLabel}
            {routePrefix}
          />
        {:else}
          <SectionSkeleton admin label={at("loading")} />
        {/if}
      {/if}
      <div
        class="admin-section-content"
        hidden={Boolean(usersStore.openedUser)}
        style:display={usersStore.openedUser ? "none" : undefined}
      >
        <CoreUpdateBanner
          {at}
          {currentLang}
          visible={active === "stats"}
          open={active === "stats" && updaterOpen}
          onopen={onOpenUpdater}
          onclose={onCloseUpdater}
        />
        <!-- Settings shows the problems in its own bar: each leads to the setting. -->
        {#if active !== "settings"}
          <ConfigAlertsBanner
            {at}
            section={active}
            desktop={!drawer.current}
            onNavigate={onSetActive}
          />
        {/if}
        {#key stageKey}
          <div
            class="admin-section-stage"
            data-admin-active-section={active}
            in:fade={sectionFade()}
            out:fade={sectionFade()}
          >
            <AdminSectionTabs
              sectionId={active}
              place={settingsPath}
              {currentLang}
              {at}
              {availableFeatures}
              {featuresResolved}
              {routePrefix}
              {onOpenUserCard}
              onNavigateSection={onSetActive}
            >
              {#snippet section()}
                {#if activeSectionComponent}
                  {const ActiveSectionComponent = $derived(activeSectionComponent)}
                  <ActiveSectionComponent
                    {api}
                    runtimeViewId={currentSection?.runtimeViewId}
                    runtimeEntry={currentSection?.runtimeEntry}
                    {at}
                    {t}
                    {availableFeatures}
                    {brand}
                    {currentLang}
                    {fmtDate}
                    {fmtDateShort}
                    {fmtMoney}
                    {featureAvailable}
                    {featuresResolved}
                    onSettingsSaved={onSaveSettings}
                    {paymentStatusVariant}
                    {panelStatusBadge}
                    {resolvedAvatarUrl}
                    {routePrefix}
                    {settingsMenu}
                    {settingsPath}
                    {userDisplayName}
                    {userInitials}
                    {userSecondaryName}
                    {appFaviconUrl}
                    {appFaviconUseCustom}
                    {appRepositoryUrl}
                    {onOpenUserCard}
                    {onOpenPaymentCard}
                    {onOpenUsersFilter}
                    {onUsersFiltersChange}
                    {onOpenSettingsPath}
                    {onSettingsPathChange}
                    {initialTicketId}
                    onNavigateSection={onSetActive}
                  />
                {:else if activeSectionLoading}
                  <SectionSkeleton admin label={at("loading")} />
                {/if}
              {/snippet}
            </AdminSectionTabs>
          </div>
        {/key}
      </div>
    </main>
  </section>
</div>

<AdminLazyModals
  {at}
  {fmtDate}
  {fmtMoney}
  {paymentStatusVariant}
  {onOpenPaymentUserCard}
  {onOpenPaymentPromoCard}
  {onOpenPartnerCard}
  {routePrefix}
/>
