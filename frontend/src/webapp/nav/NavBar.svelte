<script lang="ts">
  import {
    CreditCardCheck,
    Handshake,
    Megaphone,
    Shield,
    ShieldCheck,
  } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";

  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import { navFit } from "$lib/webapp/navFit";
  import type { NavEntry } from "$lib/webapp/navItems";
  import NavIcon from "./NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type Action = () => void;

  // The core's menu: a bar over the bottom of a phone (and the formats drawn from it
  // by the theme's attributes: a bar along the edge, tabs on top), the column at
  // the left of a computer with the settings' own pages under it.
  let {
    entries,
    brand = {},
    brandTitle = "",
    isAdmin = false,
    onAdmin = () => {},
    partnerSettingsVisible = false,
    screen = "home",
    onNotifications = () => {},
    onPartner = () => {},
    onPaymentHistory = () => {},
    onSecurity = () => {},
    t = (key) => key,
  }: {
    entries: readonly NavEntry[];
    brand?: Record<string, unknown>;
    brandTitle?: string;
    isAdmin?: boolean;
    onAdmin?: Action;
    partnerSettingsVisible?: boolean;
    screen?: string;
    onNotifications?: Action;
    onPartner?: Action;
    onPaymentHistory?: Action;
    onSecurity?: Action;
    t?: Translate;
  } = $props();

  const visibleNavItems = $derived(entries.length);
  const adminLabel = $derived(t("wa_nav_admin", {}, "Admin panel"));
</script>

<nav
  class={[
    "bottom-nav",
    {
      "bottom-nav-devices": entries.some((entry) => entry.id === "devices"),
      "bottom-nav-many": visibleNavItems > 5,
      "bottom-nav-five": visibleNavItems === 5,
      "bottom-nav-scroll": visibleNavItems > 6,
    },
  ]}
  data-part="nav"
  style={`--bottom-nav-visible-items: ${visibleNavItems}`}
  aria-label={t("wa_navigation")}
  {@attach navFit}
>
  <div class="rail-brand" aria-hidden="true">
    <BrandMark {brand} />
    <strong>{brandTitle}</strong>
  </div>
  {#each entries as entry (entry.id)}
    <button
      data-nav-level="primary"
      data-part="nav.item"
      data-nav-item={entry.id}
      data-state={entry.current ? "current" : undefined}
      class={{
        active: entry.current || entry.parent,
        "has-active-child": entry.parent,
        "attention-wrap": entry.attention,
      }}
      type="button"
      aria-label={entry.label}
      aria-current={entry.current ? "page" : undefined}
      title={entry.label}
      onclick={entry.select}
    >
      {#if entry.attention}<AttentionDot class="nav-attention-dot" />{/if}
      <NavIcon name={entry.icon} />
      <span class="bottom-nav-label">{entry.label}</span>
    </button>
  {/each}
  <div class="rail-settings-subnav">
    <button
      data-webapp-action="open-payment-history"
      data-part="nav.item"
      data-state={screen === "payment-history" ? "current" : undefined}
      class={{ active: screen === "payment-history" }}
      aria-current={screen === "payment-history" ? "page" : undefined}
      type="button"
      onclick={onPaymentHistory}
    >
      <CreditCardCheck size={18} />
      <span class="bottom-nav-label">{t("wa_payment_history_title")}</span>
    </button>
    <button
      data-part="nav.item"
      data-state={screen === "notifications" ? "current" : undefined}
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
      data-part="nav.item"
      data-state={screen === "security" ? "current" : undefined}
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
        data-part="nav.item"
        data-state={screen === "partner" ? "current" : undefined}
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
      data-part="nav.item"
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
