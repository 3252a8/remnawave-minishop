<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import {
    ArrowRight,
    CalendarDays,
    Check,
    Plus,
    RefreshCw,
    ScanQrCode,
    Smartphone,
  } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import { fitWords } from "../home/fitWords.js";
  import InstallShortcut from "../InstallShortcut.svelte";
  import type { AccountView } from "./accountFacts";
  import { notificationKey, type ChannelId, type NotificationKind } from "./settingsState";
  import WayLogo from "./WayLogo.svelte";

  // «A panel»: the ways to sign in, where the notifications go and the plan as tiles of
  // their own size, each a button to its screen; what only does something is a low one.
  let { facts, go, t }: AccountView = $props();

  const KINDS: readonly NotificationKind[] = ["system", "marketing"];
  const channelName = (id: ChannelId) =>
    id === "email" ? t("wa_security_email_source") : "Telegram";
  /** What the marks of a row say, for a screen reader. */
  const rowText = (kind: NotificationKind) =>
    facts.channels
      .map((id) => {
        const on = facts.preferences?.[notificationKey(kind, id)];
        return `${channelName(id)}: ${t(on ? "wa_settings_notify_on" : "wa_settings_notify_off")}`;
      })
      .join(", ");
</script>

{#snippet action(
  icon: typeof Smartphone,
  label: string,
  name: string,
  onclick: () => void,
  busy = false
)}
  {const Icon = $derived(icon)}
  <Card data-part="settings.group" class="settings-tile settings-tile--low">
    <Icon size={21} />
    <button class="settings-open" type="button" data-webapp-action={name} disabled={busy} {onclick}
      >{label}</button
    >
    <ArrowRight size={17} />
  </Card>
{/snippet}

<div class="settings-panel" {@attach fitWords}>
  <div class="settings-panel-grid">
    <Card data-part="settings.group" class="settings-tile settings-tile--ways">
      <div class="settings-tile-words">
        <button
          class="settings-open settings-tile-name"
          type="button"
          data-webapp-action="open-security"
          onclick={go.security}
          >{t("wa_security_title", {}, "Security")}{#if facts.attention}<AttentionDot
              position="inline"
            />{/if}</button
        >
        <strong class="settings-tile-value">{facts.waysText}</strong>
      </div>
      <div class="settings-ways" role="list">
        {#each facts.ways as way (way.id)}
          <span role="listitem">
            <WayLogo
              id={way.id}
              linked={way.linked}
              label={`${way.name}: ${t(way.linked ? "wa_settings_way_linked" : "wa_settings_way_free")}`}
            />
          </span>
        {/each}
      </div>
      {#if facts.advice}
        <p class={["settings-fact", { "is-warn": facts.advice.id !== "safe" }]}>
          {#if facts.advice.id === "safe"}<Check size={16} />{:else}<Plus size={16} />{/if}
          <span>{facts.adviceText}</span>
        </p>
      {/if}
    </Card>

    {#if facts.preferences && facts.channels.length}
      <Card data-part="settings.group" class="settings-tile settings-tile--notify">
        <div class="settings-matrix" style:--channels={facts.channels.length}>
          <div class="settings-matrix-head">
            <button
              class="settings-open settings-tile-name"
              type="button"
              data-webapp-action="open-notifications"
              onclick={go.notifications}
              >{t("wa_notification_preferences_title", {}, "Notifications")}</button
            >
            <span class="settings-matrix-channels">
              {#each facts.channels as id (id)}<WayLogo {id} size={22} />{/each}
            </span>
          </div>
          {#each KINDS as kind (kind)}
            <span
              >{t(`wa_settings_notify_${kind}`)}<span class="sr-only">. {rowText(kind)}</span></span
            >
            {#each facts.channels as id (id)}
              {const on = $derived(facts.preferences[notificationKey(kind, id)])}
              <i class="settings-mark" data-on={on ? "" : undefined} aria-hidden="true"
                >{#if on}<Check size={13} strokeWidth={3} />{/if}</i
              >
            {/each}
          {/each}
        </div>
      </Card>
    {/if}

    <Card data-part="settings.group" class="settings-tile settings-tile--plan">
      <button
        class="settings-open settings-tile-name"
        type="button"
        data-webapp-action="open-payment-history"
        onclick={go.payments}>{t("wa_settings_plan_payments")}</button
      >
      <div class="settings-tile-words">
        {#if facts.plan.state === "until"}
          <span class="settings-tile-note"
            >{t(facts.plan.trial ? "wa_settings_plan_trial_until" : "wa_settings_plan_until")}</span
          >
          <strong class="settings-tile-value"
            >{facts.plan.day} <small>{facts.plan.year}</small></strong
          >
        {:else}
          <strong class="settings-tile-value settings-tile-value--words"
            >{t(
              facts.plan.state === "none"
                ? "wa_settings_plan_none"
                : facts.plan.state === "forever"
                  ? "wa_settings_plan_forever"
                  : "wa_home_subscription_active"
            )}</strong
          >
        {/if}
      </div>
      {#if facts.plan.renews}
        <p class="settings-fact">
          {#if facts.plan.renews === "on"}<RefreshCw size={16} />{:else}<CalendarDays
              size={16}
            />{/if}
          <span
            >{t(
              facts.plan.renews === "on" ? "wa_auto_renew_enabled" : "wa_auto_renew_disabled"
            )}</span
          >
        </p>
      {/if}
    </Card>

    <div class="settings-panel-low">
      {#if go.scan}
        {@render action(ScanQrCode, t("wa_settings_qr_login_scan"), "scan-qr-login", go.scan)}
      {/if}
      <InstallShortcut {t}>
        {#snippet button({ busy, install })}
          {@render action(Smartphone, t("wa_install_shortcut"), "install-shortcut", install, busy)}
        {/snippet}
      </InstallShortcut>
    </div>
  </div>
</div>
