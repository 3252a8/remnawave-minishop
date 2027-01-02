<script lang="ts">
  import type { Component } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import {
    ArrowRight,
    BadgeCheck,
    CreditCard,
    Database,
    Gift,
    Images,
    LifeBuoy,
    LockKeyhole,
    Mail,
    Map as MapIcon,
    MessageSquare,
    RefreshCw,
    Send,
    Server,
    Shield,
    Tag,
    TriangleAlert,
    X,
  } from "$components/ui/icons.js";
  import { AdminBadge, AdminButton } from "$components/patterns/admin/index.js";
  import { getHealthStore } from "$lib/admin/context";
  import { problemTarget } from "$lib/admin/settingsProblems";
  import type { SettingsTip, SettingsTipId } from "$lib/admin/settingsTips";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { problemText } from "./problemText";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The overview of the settings: what needs attention now and what is worth setting up next.
  // A tip goes away when its setting is set; one that is of no use to the shop can be hidden.
  let {
    tips,
    alerts,
    onjump,
  }: {
    tips: readonly SettingsTip[];
    alerts: readonly HealthAlert[];
    onjump: (key: string) => void;
  } = $props();

  const HIDDEN = "minishop_admin_settings_tips_hidden";
  /** The list of the screens stays near: a phone shows fewer tips at once. */
  const phone = new MediaQuery("max-width: 640px", false);
  const ICONS: Record<SettingsTipId, Component<{ size?: number | string }>> = {
    maintenance: LockKeyhole,
    no_login: LockKeyhole,
    log_chat: Send,
    backups: Database,
    antiflood: Shield,
    name: Tag,
    logo: Images,
    support: LifeBuoy,
    mail: Mail,
    spare_payment: CreditCard,
    reminders: MessageSquare,
    guides: MapIcon,
    referral: Gift,
    auto_maintenance: RefreshCw,
    server_status: Server,
  };

  const page = getSettingsPage();
  const health = getHealthStore();
  const at = $derived(page.tools.at);
  let hidden = $state<string[]>(readHidden());
  let all = $state(false);

  const problems = $derived(tips.filter((tip) => tip.weight === "problem"));
  const advice = $derived(tips.filter((tip) => tip.weight !== "problem"));
  const open = $derived(advice.filter((tip) => !hidden.includes(tip.id)));
  const limit = $derived(phone.current ? 3 : 6);
  const shown = $derived(all ? open : open.slice(0, limit));
  const putAside = $derived(advice.length - open.length);

  function readHidden(): string[] {
    try {
      const saved: unknown = JSON.parse(window.localStorage.getItem(HIDDEN) || "[]");
      return Array.isArray(saved) ? saved.map(String) : [];
    } catch {
      return [];
    }
  }
  function setHidden(next: string[]): void {
    hidden = next;
    try {
      window.localStorage.setItem(HIDDEN, JSON.stringify(next));
    } catch {
      // Private windows may refuse the storage: the choice lasts until the page is left.
    }
  }
  function go(place: { setting?: string; path?: string[] }): void {
    if (place.setting) onjump(place.setting);
    else if (place.path) page.openPath(place.path);
  }
</script>

{#snippet notice(severity: string, text: string, onopen: (() => void) | undefined)}
  <li class="admin-settings-warning" data-severity={severity}>
    <TriangleAlert size={22} aria-hidden="true" />
    <div class="admin-settings-warning-copy"><p>{text}</p></div>
    {#if onopen}
      <AdminButton class="admin-settings-warning-action" size="sm" onclick={onopen}
        >{at("settings_problem_show")}<ArrowRight size={14} aria-hidden="true" /></AdminButton
      >
    {/if}
  </li>
{/snippet}

{#if alerts.length || problems.length}
  <section class="settings-home" data-settings-attention>
    <header>
      <h3>{at("settings_state_problem")}</h3>
      {#if alerts.length}
        <AdminButton
          size="sm"
          variant="ghost"
          disabled={health.healthLoading}
          onclick={() => void health.loadHealth({ refresh: true })}
          ><RefreshCw size={13} aria-hidden="true" />{at("health_refresh")}</AdminButton
        >
      {/if}
    </header>
    <ul class="settings-screen-problems">
      {#each problems as tip (tip.id)}
        {@render notice("error", at(`settings_tip_${tip.id}_hint`), () => go(tip))}
      {/each}
      {#each alerts as alert (alert.id)}
        {const target = $derived(problemTarget(alert))}
        {@render notice(
          alert.severity,
          problemText(alert, at),
          target ? () => go(target) : undefined
        )}
      {/each}
    </ul>
  </section>
{/if}

{#if advice.length}
  <section class="settings-home" data-settings-tips>
    <header>
      <h3>{at("settings_tips")}</h3>
      {#if putAside}
        <AdminButton size="sm" variant="ghost" onclick={() => setHidden([])}
          >{at("settings_tips_restore", { count: putAside })}</AdminButton
        >
      {/if}
    </header>
    {#if open.length}
      <ul class="tips">
        {#each shown as tip (tip.id)}
          {const Icon = $derived(ICONS[tip.id])}
          <li data-settings-tip={tip.id} data-weight={tip.weight}>
            <span class="mark" aria-hidden="true"><Icon size={26} /></span>
            <div class="words">
              <strong id="settings-tip-{tip.id}"
                >{at(`settings_tip_${tip.id}`)}
                {#if tip.weight === "important"}
                  <AdminBadge variant="warning">{at("settings_tip_important")}</AdminBadge>
                {/if}</strong
              >
              <p>{at(`settings_tip_${tip.id}_hint`)}</p>
              <AdminButton
                size="sm"
                aria-describedby="settings-tip-{tip.id}"
                onclick={() => go(tip)}
                >{at("settings_tip_open")}<ArrowRight size={14} aria-hidden="true" /></AdminButton
              >
            </div>
            <AdminButton
              class="tip-hide"
              variant="icon"
              size="icon"
              aria-label={at("settings_tip_hide")}
              aria-describedby="settings-tip-{tip.id}"
              title={at("settings_tip_hide")}
              onclick={() => setHidden([...hidden, tip.id])}><X size={15} /></AdminButton
            >
          </li>
        {/each}
      </ul>
      {#if open.length > limit}
        <AdminButton variant="ghost" size="sm" aria-expanded={all} onclick={() => (all = !all)}
          >{all
            ? at("settings_tips_less")
            : at("settings_tips_more", { count: open.length - limit })}</AdminButton
        >
      {/if}
    {:else}
      <p class="done"><BadgeCheck size={17} aria-hidden="true" />{at("settings_tips_done")}</p>
    {/if}
  </section>
{/if}

<style>
  .settings-home {
    container: settings-home / inline-size;
    display: grid;
    gap: 10px;
    min-width: 0;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 4px 12px;
    min-height: 30px;
  }
  h3 {
    margin: 0;
    font-size: 15px;
    font-weight: 650;
  }
  .settings-screen-problems {
    margin: 0;
  }
  .settings-home .admin-settings-warning {
    margin: 0;
  }
  .settings-home > :global(.admin-btn) {
    justify-self: start;
  }
  .tips {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
    gap: 12px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .tips > li {
    position: relative;
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr);
    gap: 14px;
    padding: 14px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-surface);
  }
  .tips > li[data-weight="important"] {
    border-color: var(--warning-border);
  }
  .mark {
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
    border-radius: 13px;
    background: var(--admin-surface-2);
    color: var(--accent);
  }
  .tips > li[data-weight="important"] .mark {
    color: var(--warning-text);
  }
  .words {
    display: grid;
    grid-template-rows: auto 1fr auto;
    gap: 4px;
    min-width: 0;
  }
  .words > :global(.admin-btn) {
    justify-self: start;
    margin-top: 6px;
  }
  strong {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
    padding-right: 26px;
    font-size: 14px;
    font-weight: 600;
    line-height: 1.35;
  }
  p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .tips :global(.tip-hide.admin-btn.admin-btn-icon) {
    position: absolute;
    top: 8px;
    right: 8px;
    width: 28px;
    min-width: 28px;
    height: 28px;
    min-height: 28px;
    border-color: transparent;
    background: transparent;
    color: var(--admin-muted);
  }
  .tips :global(.tip-hide.admin-btn.admin-btn-icon:hover) {
    color: var(--admin-text);
  }
  .done {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .done > :global(svg) {
    flex: none;
    color: var(--success-text, var(--success));
  }
  @container settings-home (max-width: 520px) {
    .admin-settings-warning > :global(.admin-settings-warning-action) {
      grid-column: 2;
      justify-self: start;
      width: auto;
    }
  }
</style>
