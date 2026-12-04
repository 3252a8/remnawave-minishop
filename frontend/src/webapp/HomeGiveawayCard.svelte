<script lang="ts">
  import { onMount } from "svelte";
  import {
    CheckCircle2,
    ExternalLink,
    Gift,
    RefreshCw,
    Ticket,
    UsersRound,
  } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import type { components } from "$lib/api/openapi.generated.js";
  import type { OpenLinkAction, Translate } from "$lib/webapp/types.js";

  type GiveawayStatus = components["schemas"]["GiveawayStatusOut"];

  let {
    api,
    openExternalLink,
    t,
  }: {
    api: ApiClient["api"];
    openExternalLink: OpenLinkAction;
    t: Translate;
  } = $props();

  let status = $state<GiveawayStatus | null>(null);
  let loading = $state(true);
  let joining = $state(false);
  let loadFailed = $state(false);
  let feedbackKey = $state<string>("");

  async function refreshStatus(): Promise<void> {
    loading = true;
    loadFailed = false;
    try {
      const result = unwrap(await api("/giveaway/status"));
      status = result.giveaway;
    } catch {
      loadFailed = true;
    } finally {
      loading = false;
    }
  }

  async function joinGiveaway(): Promise<void> {
    if (joining) return;
    joining = true;
    feedbackKey = "";
    try {
      const result = unwrap(await api("/giveaway/join", { method: "POST" }));
      status = result.giveaway;
      const state = result.giveaway.join_state;
      if (state === "channel_required") {
        feedbackKey = "wa_giveaway_notice_channel_required";
      } else if (state === "telegram_required") {
        feedbackKey = "wa_giveaway_notice_telegram_required";
      } else if (state === "channel_check_failed") {
        feedbackKey = "wa_giveaway_notice_channel_check_failed";
      } else if (state === "joined" || state === "already_joined") {
        feedbackKey = result.giveaway.has_active_access
          ? "wa_giveaway_notice_joined"
          : "wa_giveaway_notice_need_access";
      }
    } catch {
      feedbackKey = "wa_giveaway_notice_error";
    } finally {
      joining = false;
    }
  }

  onMount(() => {
    void refreshStatus();
  });

  const channelNeedsSub = $derived(
    Boolean(
      status &&
      status.channel_required &&
      status.channel_verified !== true &&
      (!status.joined || status.join_state === "channel_required")
    )
  );
</script>

{#if status?.enabled}
  <Card class="home-giveaway-card" data-webapp-card="giveaway">
    <div class="giveaway-head">
      <div class="giveaway-title-wrap">
        <span class="giveaway-icon" aria-hidden="true">
          <Gift size={20} />
        </span>
        <div class="giveaway-title-text">
          <h3>{t("wa_giveaway_title", {}, "Giveaway")}</h3>
          <small>
            {#if status.eligible}
              {t("wa_giveaway_status_eligible", {}, "You are participating")}
            {:else if status.joined && !status.has_active_access}
              {t("wa_giveaway_status_need_access", {}, "Activate access to earn tickets")}
            {:else if status.joined}
              {t("wa_giveaway_status_pending_channel", {}, "Channel check required")}
            {:else}
              {t("wa_giveaway_status_not_joined", {}, "Confirm entry to earn tickets")}
            {/if}
          </small>
        </div>
      </div>

      <div class="giveaway-ticket-badge" data-webapp-giveaway-tickets={status.total_tickets}>
        <Ticket size={16} />
        <strong>{status.total_tickets}</strong>
        <span>{t("wa_giveaway_tickets_short", {}, "tickets")}</span>
      </div>
    </div>

    <div class="giveaway-breakdown">
      <div class="giveaway-row" class:is-earned={status.base_tickets > 0}>
        <span class="giveaway-row-label">
          <CheckCircle2 size={15} />
          {t("wa_giveaway_rule_base", {}, "Participation + active access")}
        </span>
        <strong class="giveaway-row-val">+{status.base_tickets}</strong>
      </div>

      <div class="giveaway-row" class:is-earned={status.payment_tickets > 0}>
        <span class="giveaway-row-label">
          <CheckCircle2 size={15} />
          {t(
            "wa_giveaway_rule_payment",
            { amount: Math.round(status.min_payment_rub) },
            "Subscription payment"
          )}
        </span>
        <strong class="giveaway-row-val">
          {status.payment_tickets > 0 ? `+${status.payment_tickets}` : "0 / +3"}
        </strong>
      </div>

      <div class="giveaway-row" class:is-earned={status.referral_tickets > 0}>
        <span class="giveaway-row-label">
          <UsersRound size={15} />
          {t(
            "wa_giveaway_rule_referrals",
            { count: status.qualified_referrals_count },
            "Invited friends with VPN"
          )}
        </span>
        <strong class="giveaway-row-val">+{status.referral_tickets}</strong>
      </div>
    </div>

    {#if feedbackKey}
      <p class="giveaway-feedback" role="status">{t(feedbackKey)}</p>
    {/if}

    <div class="giveaway-actions">
      {#if !status.joined || status.join_state === "channel_required"}
        {#if channelNeedsSub && status.channel_url}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onclick={() => status?.channel_url && openExternalLink(status.channel_url)}
          >
            <ExternalLink size={15} />
            {t("wa_giveaway_subscribe_channel", {}, "Subscribe to channel")}
          </Button>
        {/if}
        <Button
          type="button"
          size="sm"
          variant="default"
          disabled={joining}
          data-webapp-action="giveaway-join"
          onclick={joinGiveaway}
        >
          <Gift size={15} />
          {joining
            ? t("wa_giveaway_joining", {}, "Checking…")
            : status.join_state === "channel_required"
              ? t("wa_giveaway_recheck_join", {}, "Check & join")
              : t("wa_giveaway_join_button", {}, "Join giveaway")}
        </Button>
      {:else}
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={loading}
          data-webapp-action="giveaway-refresh"
          onclick={refreshStatus}
        >
          <RefreshCw size={14} />
          {t("wa_giveaway_refresh", {}, "Refresh tickets")}
        </Button>
      {/if}
    </div>
  </Card>
{:else if loadFailed && !loading}
  <!-- Fail silently on transient status error so the home screen stays uncluttered. -->
{/if}

<style>
  :global(section.home-giveaway-card) {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 12px 14px;
  }
  .giveaway-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }
  .giveaway-title-wrap {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .giveaway-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
    flex: 0 0 auto;
  }
  .giveaway-title-text {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .giveaway-title-text h3 {
    margin: 0;
    font-size: 15px;
    line-height: 1.25;
  }
  .giveaway-title-text small {
    color: var(--muted);
    font-size: 12px;
    line-height: 1.3;
  }
  .giveaway-ticket-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 5px 10px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
    font-size: 13px;
    flex: 0 0 auto;
  }
  .giveaway-ticket-badge strong {
    font-size: 16px;
    line-height: 1;
  }
  .giveaway-breakdown {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 8px 10px;
    border-radius: 10px;
    background: color-mix(in srgb, var(--surface-2, var(--card)) 65%, transparent);
    border: 1px solid color-mix(in srgb, var(--border) 70%, transparent);
  }
  .giveaway-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
    color: var(--muted);
  }
  .giveaway-row.is-earned {
    color: var(--text);
  }
  .giveaway-row-label {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .giveaway-row.is-earned .giveaway-row-label > :global(svg) {
    color: var(--accent);
  }
  .giveaway-row-val {
    flex: 0 0 auto;
    font-variant-numeric: tabular-nums;
  }
  .giveaway-feedback {
    margin: 0;
    font-size: 12px;
    line-height: 1.35;
    color: var(--muted);
  }
  .giveaway-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
