<script lang="ts">
  import type { Snippet } from "svelte";
  import {
    ArrowRight,
    CreditCardCheck,
    Megaphone,
    ScanQrCode,
    Shield,
    Smartphone,
  } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import InstallShortcut from "../InstallShortcut.svelte";
  import type { AccountView } from "./accountFacts";

  // The rows of «Account» with a value at the end: the whole of «Values», and what stands
  // beside the two columns of «Channels». A row the view shows elsewhere is left out.
  let {
    facts,
    go,
    security,
    ways,
    notifications = [],
    t,
  }: AccountView & {
    security?: { text: string; warn?: boolean };
    /** Marks at the end of the security row in place of its words. */
    ways?: Snippet;
    /** The lines of the notifications row; none for no row. */
    notifications?: readonly string[];
  } = $props();

  const plan = $derived.by(() => {
    const { state, date, renews } = facts.plan;
    // The profile above has said the end: here only whether it renews.
    if (facts.planSaid)
      return renews ? t(renews === "on" ? "wa_auto_renew_title" : "wa_settings_no_renew") : "";
    if (state === "until") return t("wa_settings_profile_until", { date });
    if (state === "forever") return t("wa_settings_plan_forever");
    return state === "none" ? t("wa_settings_plan_none") : "";
  });
</script>

{#snippet row(
  icon: typeof Shield,
  title: string,
  name: string,
  onclick: () => void,
  lines: readonly string[],
  warn = false,
  tail: Snippet | undefined = undefined,
  busy = false
)}
  {const Icon = $derived(icon)}
  <button
    class="settings-value-row"
    data-part="list.row"
    data-webapp-action={name}
    type="button"
    disabled={busy}
    {onclick}
  >
    <span class="settings-value-icon" aria-hidden="true"><Icon size={21} /></span>
    <strong
      >{title}{#if name === "open-security" && facts.attention}<AttentionDot
          position="inline"
        />{/if}</strong
    >
    {#if lines.some(Boolean)}
      <small class={{ "is-warn": warn }}
        >{#each lines as line, index (index)}<span>{line}</span>{/each}</small
      >
    {/if}
    {@render tail?.()}
    <ArrowRight size={17} />
  </button>
{/snippet}

{@render row(
  Shield,
  t("wa_security_title", {}, "Security"),
  "open-security",
  go.security,
  security ? [security.text] : [],
  security?.warn,
  ways
)}
{#if facts.preferences && notifications.length}
  {@render row(
    Megaphone,
    t("wa_notification_preferences_title", {}, "Notifications"),
    "open-notifications",
    go.notifications,
    notifications
  )}
{/if}
{@render row(
  CreditCardCheck,
  t("wa_settings_plan_payments"),
  "open-payment-history",
  go.payments,
  plan ? [plan] : []
)}
{#if go.scan}
  {@render row(ScanQrCode, t("wa_settings_qr_login_scan"), "scan-qr-login", go.scan, [])}
{/if}
<InstallShortcut {t}>
  {#snippet button({ busy, install })}
    {@render row(
      Smartphone,
      t("wa_install_shortcut"),
      "install-shortcut",
      install,
      [],
      false,
      undefined,
      busy
    )}
  {/snippet}
</InstallShortcut>
