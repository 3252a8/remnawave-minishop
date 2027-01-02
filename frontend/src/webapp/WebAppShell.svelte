<script lang="ts">
  import type { Snippet } from "svelte";
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import type { UserNavigationItem } from "$lib/webapp/extensionHost";
  import { onMount } from "svelte";
  import { innerWidth } from "svelte/reactivity/window";
  import { THEME_SHELL_SETTINGS } from "$lib/theme/looks";
  import { provideCabinetNav } from "$lib/webapp/navContext";
  import { navEntries, type ThemeNav } from "$lib/webapp/navItems";
  import NavMenu from "./nav/NavMenu.svelte";
  import ThemeEffectSurface from "./ThemeEffectSurface.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type Action = () => void;

  type Props = {
    nav?: ThemeNav | null;
    extensionNavigation?: UserNavigationItem[];
    activeTab?: string;
    brand?: Record<string, unknown>;
    brandTitle?: string;
    /** The theme's room at the sides of this screen: plugins' blocks beside it keep it too. */
    sidePad?: number;
    bonusesNavigationVisible?: boolean;
    children?: Snippet;
    devicesEnabled?: boolean;
    goDevices: Action;
    goHome: Action;
    goInvite: Action;
    goPartner: Action;
    partnerNavigationVisible?: boolean;
    partnerSettingsVisible?: boolean;
    goSettings: Action;
    goNotifications: Action;
    goPaymentHistory: Action;
    goSecurity: Action;
    goSupport: Action;
    hasUnlinkedIdentity?: boolean;
    isAdmin?: boolean;
    openAdminPanel: Action;
    screen?: string;
    supportEnabled?: boolean;
    supportUnreadCount?: number;
    supportUnreadLoaded?: boolean;
    supportUnreadLoading?: boolean;
    t: Translate;
  };

  let {
    nav = null,
    extensionNavigation = [],
    screen = "home",
    activeTab = "home",
    brand = {},
    brandTitle = "",
    sidePad,
    bonusesNavigationVisible = true,
    devicesEnabled = false,
    supportEnabled = true,
    supportUnreadCount = 0,
    supportUnreadLoading = false,
    supportUnreadLoaded = false,
    hasUnlinkedIdentity,
    isAdmin,
    openAdminPanel,
    goDevices,
    goHome,
    goInvite,
    goPartner,
    partnerNavigationVisible = false,
    partnerSettingsVisible = false,
    goSupport,
    goSettings,
    goNotifications,
    goPaymentHistory,
    goSecurity,
    t,
    children,
  }: Props = $props();

  // The menu's items, the same for every format; the home screen's tiles take them
  // from here when the theme has no menu (lib/webapp/navContext.ts).
  let pathname = $state(window.location.pathname);
  onMount(() => {
    const update = () => {
      pathname = window.location.pathname;
    };
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  });
  function openExtension(path: string) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  const entries = $derived(
    navEntries(
      {
        activeTab,
        screen,
        pathname,
        labels: {
          home: t("wa_nav_home"),
          invite: t("wa_nav_bonuses"),
          partner: t("wa_nav_partner"),
          devices: t("wa_nav_devices"),
          support: t("wa_nav_support"),
          settings: t("wa_nav_settings"),
        },
        bonuses: bonusesNavigationVisible,
        partner: partnerNavigationVisible,
        devices: devicesEnabled,
        support: supportEnabled,
        supportAttention: Boolean(
          supportUnreadCount || (supportUnreadLoading && !supportUnreadLoaded)
        ),
        settingsAttention: Boolean(hasUnlinkedIdentity),
        settingsChild:
          ["payment-history", "notifications", "security"].includes(screen) ||
          (screen === "partner" && partnerSettingsVisible),
        actions: {
          home: goHome,
          invite: goInvite,
          partner: goPartner,
          devices: goDevices,
          support: goSupport,
          settings: goSettings,
        },
        extensions: extensionNavigation,
        openExtension,
      },
      nav?.layout ?? null
    )
  );
  // The format drawn now: the phone's below 1024 px, the computer's from there (as the CSS).
  const wide = $derived((innerWidth.current ?? 0) >= 1024);
  const format = $derived(
    wide
      ? (nav?.formats.desktop ?? THEME_SHELL_SETTINGS.nav_desktop.default)
      : (nav?.formats.phone ?? THEME_SHELL_SETTINGS.nav.default)
  );
  provideCabinetNav({
    get entries() {
      return entries;
    },
    get launcher() {
      return format === "launcher";
    },
  });
</script>

<div
  class={["phone-screen", { "home-screen": screen === "home" }]}
  data-part="shell.screen"
  style="position:relative;isolation:isolate"
  style:--side-pad={sidePad === undefined ? undefined : `${sidePad}px`}
>
  <ThemeEffectSurface name="shell.background" />
  {#if screen === "install" || screen === "invite" || screen === "partner" || screen === "devices" || screen === "family" || screen === "support" || screen === "settings" || screen === "notifications" || screen === "payment-history" || screen === "security" || screen === "status" || screen === "surveys"}
    <header class="app-header accent-title" data-part="shell.header">
      <div class="brand-row">
        <BrandMark {brand} />
        <strong>{brandTitle}</strong>
      </div>
    </header>
  {/if}

  {@render children?.()}

  <NavMenu
    {entries}
    {format}
    {screen}
    {brand}
    {brandTitle}
    {isAdmin}
    onAdmin={openAdminPanel}
    onHome={goHome}
    onPartner={goPartner}
    {partnerSettingsVisible}
    onNotifications={goNotifications}
    onPaymentHistory={goPaymentHistory}
    onSecurity={goSecurity}
    {t}
  />
</div>
