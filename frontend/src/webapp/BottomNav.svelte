<script lang="ts">
  import {
    Gift,
    Handshake,
    Home,
    LifeBuoy,
    Megaphone,
    CreditCardCheck,
    Settings as SettingsIcon,
    Shield,
    ShieldCheck,
    Smartphone,
    Star,
  } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";

  import type { UserNavigationItem } from "$lib/webapp/extensionHost";
  import { onMount } from "svelte";
  import BrandMark from "$lib/webapp/BrandMark.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type Action = () => void;

  type Props = {
    extensionNavigation?: UserNavigationItem[];
    activeTab?: string;
    brand?: Record<string, unknown>;
    brandTitle?: string;
    bonusesNavigationVisible?: boolean;
    devicesEnabled?: boolean;
    hasUnlinkedIdentity?: boolean;
    isAdmin?: boolean;
    onAdmin?: Action;
    onDevices?: Action;
    onHome?: Action;
    onInvite?: Action;
    onPartner?: Action;
    partnerNavigationVisible?: boolean;
    partnerSettingsVisible?: boolean;
    onSettings?: Action;
    onNotifications?: Action;
    onPaymentHistory?: Action;
    onSecurity?: Action;
    screen?: string;
    onSupport?: Action;
    supportEnabled?: boolean;
    supportUnreadCount?: number;
    supportUnreadLoaded?: boolean;
    supportUnreadLoading?: boolean;
    t?: Translate;
  };

  let {
    extensionNavigation = [],
    activeTab = "home",
    brand = {},
    brandTitle = "",
    bonusesNavigationVisible = true,
    devicesEnabled = false,
    supportEnabled = true,
    supportUnreadCount = 0,
    supportUnreadLoading = false,
    supportUnreadLoaded = false,
    hasUnlinkedIdentity = false,
    isAdmin = false,
    onAdmin = () => {},
    onDevices = () => {},
    onHome = () => {},
    onInvite = () => {},
    onPartner = () => {},
    partnerNavigationVisible = false,
    partnerSettingsVisible = false,
    screen = "home",
    onSupport = () => {},
    onSettings = () => {},
    onNotifications = () => {},
    onPaymentHistory = () => {},
    onSecurity = () => {},
    t = (key) => key,
  }: Props = $props();

  const visibleNavItems = $derived(
    2 +
      extensionNavigation.length +
      (bonusesNavigationVisible ? 1 : 0) +
      (partnerNavigationVisible ? 1 : 0) +
      (devicesEnabled ? 1 : 0) +
      (supportEnabled ? 1 : 0)
  );
  const settingsChild = $derived(
    ["payment-history", "notifications", "security"].includes(screen) ||
      (screen === "partner" && partnerSettingsVisible)
  );
  const adminLabel = $derived(t("wa_nav_admin", {}, "Admin panel"));
  const extensionIcons = {
    star: Star,
    gift: Gift,
    device: Smartphone,
    home: Home,
    support: LifeBuoy,
    settings: SettingsIcon,
    shield: Shield,
  };
  let pathname = $state(window.location.pathname);
  onMount(() => {
    const update = () => {
      pathname = window.location.pathname;
    };
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  });
  function navigateExtension(path: string) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
</script>

{#snippet primary(id: string, label: string, Icon: typeof Home, onclick: Action, attention = false)}
  {const parent = $derived(id === "settings" && settingsChild)}
  <button
    data-nav-level="primary"
    class={{ active: activeTab === id, "has-active-child": parent, "attention-wrap": attention }}
    type="button"
    aria-label={label}
    aria-current={activeTab === id && !parent ? "page" : undefined}
    title={label}
    {onclick}
  >
    {#if attention}<AttentionDot class="nav-attention-dot" />{/if}
    <Icon size={21} />
    <span class="bottom-nav-label">{label}</span>
  </button>
{/snippet}

<nav
  class={[
    "bottom-nav",
    {
      "bottom-nav-devices": devicesEnabled,
      "bottom-nav-many": visibleNavItems > 5,
      "bottom-nav-five": visibleNavItems === 5,
      "bottom-nav-scroll": visibleNavItems > 6,
    },
  ]}
  style={`--bottom-nav-visible-items: ${visibleNavItems}`}
  aria-label={t("wa_navigation")}
>
  <div class="rail-brand" aria-hidden="true">
    <BrandMark {brand} />
    <strong>{brandTitle}</strong>
  </div>
  {@render primary("home", t("wa_nav_home"), Home, onHome)}
  {#if bonusesNavigationVisible}
    {@render primary("invite", t("wa_nav_bonuses"), Gift, onInvite)}
  {/if}
  {#if partnerNavigationVisible}
    {@render primary("partner", t("wa_nav_partner"), Handshake, onPartner)}
  {/if}
  {#if devicesEnabled}
    {@render primary("devices", t("wa_nav_devices"), Smartphone, onDevices)}
  {/if}
  {#if supportEnabled}
    {@render primary(
      "support",
      t("wa_nav_support"),
      LifeBuoy,
      onSupport,
      Boolean(supportUnreadCount || (supportUnreadLoading && !supportUnreadLoaded))
    )}
  {/if}
  {@render primary("settings", t("wa_nav_settings"), SettingsIcon, onSettings, hasUnlinkedIdentity)}
  {#each extensionNavigation as item (item.id)}
    {const Icon = $derived(extensionIcons[item.icon as keyof typeof extensionIcons] || Star)}
    <button
      data-nav-level="primary"
      class={{ active: screen === "extensions" && pathname === item.path }}
      aria-current={screen === "extensions" && pathname === item.path ? "page" : undefined}
      type="button"
      onclick={() => navigateExtension(item.path)}
      aria-label={item.label}
      title={item.label}
    >
      <Icon size={21} /><span class="bottom-nav-label">{item.label}</span>
    </button>
  {/each}
  <div class="rail-settings-subnav">
    <button
      data-webapp-action="open-payment-history"
      class={{ active: screen === "payment-history" }}
      aria-current={screen === "payment-history" ? "page" : undefined}
      type="button"
      onclick={onPaymentHistory}
    >
      <CreditCardCheck size={18} />
      <span class="bottom-nav-label">{t("wa_payment_history_title")}</span>
    </button>
    <button
      class={{ active: screen === "notifications" }}
      aria-current={screen === "notifications" ? "page" : undefined}
      type="button"
      onclick={onNotifications}
    >
      <Megaphone size={18} />
      <span class="bottom-nav-label"
        >{t("wa_notification_preferences_title", {}, "Notifications")}</span
      >
    </button>
    <button
      class={{ active: screen === "security" }}
      aria-current={screen === "security" ? "page" : undefined}
      type="button"
      onclick={onSecurity}
    >
      <ShieldCheck size={18} />
      <span class="bottom-nav-label">{t("wa_security_title", {}, "Security")}</span>
    </button>
    {#if partnerSettingsVisible}
      <button
        class={{ active: screen === "partner" }}
        aria-current={screen === "partner" ? "page" : undefined}
        type="button"
        onclick={onPartner}
      >
        <Handshake size={18} />
        <span class="bottom-nav-label">{t("wa_nav_partner")}</span>
      </button>
    {/if}
  </div>
  {#if isAdmin}
    <button
      data-nav-level="primary"
      class="rail-admin-entry"
      type="button"
      aria-label={adminLabel}
      title={adminLabel}
      onclick={onAdmin}
    >
      <Shield size={21} />
      <span class="bottom-nav-label">{adminLabel}</span>
    </button>
  {/if}
</nav>
