<script lang="ts">
  import { onMount } from "svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminDashboardGrid,
    AdminDashboardStack,
    AdminEmptyState,
    AdminEntityLink,
    AdminKpiTile,
    AdminListToolbar,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import Input from "$components/ui/input.svelte";
  import { Download, Gift, RefreshCw, Sliders, Ticket, UsersRound } from "$components/ui/icons.js";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import type { components } from "$lib/api/openapi.generated.js";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type AdminGiveawayOverview = components["schemas"]["AdminGiveawayOverviewOut"];
  type AdminGiveawayParticipant = components["schemas"]["AdminGiveawayParticipantOut"];

  let {
    api,
    at = (key) => key,
    fmtDate = (value) => String(value || "—"),
    onOpenUserCard = () => {},
    onOpenSettingsPath = () => {},
  }: {
    api: ApiClient["api"];
    at?: TranslateFn;
    fmtDate?: (value: unknown) => string;
    onOpenUserCard?: (id: number) => void;
    onOpenSettingsPath?: (path?: unknown) => void;
  } = $props();

  let overview = $state<AdminGiveawayOverview | null>(null);
  let loading = $state(true);
  let failed = $state(false);
  let query = $state("");

  async function load(): Promise<void> {
    loading = true;
    failed = false;
    try {
      const result = unwrap(await api("/admin/giveaway"));
      overview = result.giveaway;
    } catch {
      failed = true;
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    void load();
  });

  const filteredParticipants = $derived.by<AdminGiveawayParticipant[]>(() => {
    const items = overview?.participants ?? [];
    const term = query.trim().toLowerCase();
    if (!term) return items;
    return items.filter(
      (item) =>
        String(item.user_id).includes(term) ||
        String(item.telegram_id ?? "").includes(term) ||
        item.username.toLowerCase().includes(term) ||
        item.masked_participant.toLowerCase().includes(term)
    );
  });

  function downloadExport(kind: "internal" | "public"): void {
    const url = `/api/admin/giveaway/export.csv?kind=${kind}`;
    window.open(url, "_blank", "noopener");
  }

  function accessBadgeVariant(status: string): "success" | "warning" | "muted" {
    if (status === "paid") return "success";
    if (status === "trial" || status === "bonus") return "warning";
    return "muted";
  }

  function accessLabel(status: string): string {
    if (status === "paid") return at("giveaway_access_paid", {}, "Paid");
    if (status === "trial") return at("giveaway_access_trial", {}, "Trial");
    if (status === "bonus") return at("giveaway_access_bonus", {}, "Bonus");
    return at("giveaway_access_none", {}, "None");
  }

  function ticketRangeLabel(item: AdminGiveawayParticipant): string {
    if (!item.eligible || item.ticket_from == null || item.ticket_to == null) return "—";
    return item.ticket_from === item.ticket_to
      ? `#${item.ticket_from}`
      : `#${item.ticket_from}–#${item.ticket_to}`;
  }
</script>

<AdminDashboardStack>
  <AdminDashboardGrid>
    <AdminKpiTile
      label={at("giveaway_kpi_total_tickets", {}, "Total tickets")}
      value={overview?.total_tickets ?? 0}
      tone="accent"
      {loading}
    >
      {#snippet icon()}<Ticket size={15} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("giveaway_kpi_eligible", {}, "Eligible participants")}
      value={overview?.eligible_participants ?? 0}
      hint={overview
        ? at(
            "giveaway_kpi_confirmations_hint",
            { total: overview.confirmations_total },
            `Confirmed: ${overview.confirmations_total}`
          )
        : ""}
      tone="success"
      {loading}
    >
      {#snippet icon()}<UsersRound size={15} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("giveaway_kpi_payments", {}, "Payment bonuses (+3)")}
      value={overview?.payment_bonuses_count ?? 0}
      tone="info"
      {loading}
    >
      {#snippet icon()}<Gift size={15} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("giveaway_kpi_referrals", {}, "Qualified friends (+2)")}
      value={overview?.qualified_referrals_total ?? 0}
      tone="default"
      {loading}
    >
      {#snippet icon()}<UsersRound size={15} />{/snippet}
    </AdminKpiTile>
  </AdminDashboardGrid>

  {#if overview && !overview.enabled}
    <div class="giveaway-status-banner">
      <div class="giveaway-status-text">
        <AdminBadge variant="warning">{at("giveaway_state_disabled", {}, "Disabled")}</AdminBadge>
        <span>
          {at(
            "giveaway_disabled_hint",
            { slug: overview.slug },
            "Enable the giveaway in General Settings to show it to users."
          )}
        </span>
      </div>
      <AdminButton variant="default" size="sm" onclick={() => onOpenSettingsPath("general")}>
        <Sliders size={14} />
        {at("giveaway_open_settings", {}, "Open settings")}
      </AdminButton>
    </div>
  {/if}

  <AdminListToolbar
    total={filteredParticipants.length}
    totalLabel={at("giveaway_participants_count", {}, "Participants")}
  >
    {#snippet search()}
      <Input
        type="search"
        bind:value={query}
        placeholder={at("giveaway_search_placeholder", {}, "Search by ID or @username")}
      />
    {/snippet}
    {#snippet actions()}
      <AdminButton variant="default" size="sm" onclick={load} disabled={loading}>
        <RefreshCw size={14} />
        {at("refresh", {}, "Refresh")}
      </AdminButton>
      <AdminButton
        variant="default"
        size="sm"
        onclick={() => downloadExport("internal")}
        disabled={!overview}
      >
        <Download size={14} />
        {at("giveaway_export_internal", {}, "Internal CSV")}
      </AdminButton>
      <AdminButton
        variant="primary"
        size="sm"
        onclick={() => downloadExport("public")}
        disabled={!overview}
      >
        <Download size={14} />
        {at("giveaway_export_public", {}, "Public CSV")}
      </AdminButton>
    {/snippet}
  </AdminListToolbar>

  {#if loading && !overview}
    <AdminTableSkeleton
      rows={5}
      headers={[
        at("giveaway_col_user", {}, "Participant"),
        at("giveaway_col_masked", {}, "Public mask"),
        at("giveaway_col_joined", {}, "Confirmed"),
        at("giveaway_col_access", {}, "Access"),
        at("giveaway_col_status", {}, "Status"),
        at("giveaway_col_breakdown", {}, "Breakdown"),
        at("giveaway_col_tickets", {}, "Tickets"),
      ]}
    />
  {:else if failed}
    <AdminEmptyState title={at("giveaway_load_failed", {}, "Failed to load giveaway data")}>
      {#snippet actions()}
        <AdminButton variant="default" size="sm" onclick={load}>
          <RefreshCw size={14} />
          {at("refresh", {}, "Refresh")}
        </AdminButton>
      {/snippet}
    </AdminEmptyState>
  {:else if filteredParticipants.length === 0}
    <AdminEmptyState
      title={at("giveaway_empty_title", {}, "No confirmed participants yet")}
      description={at(
        "giveaway_empty_hint",
        { slug: overview?.slug || "giveaway-ym" },
        "Users who confirm participation in the bot or Mini App will appear here."
      )}
    />
  {:else}
    <AdminTable>
      <thead>
        <tr>
          <th>{at("giveaway_col_user", {}, "Participant")}</th>
          <th>{at("giveaway_col_masked", {}, "Public mask")}</th>
          <th>{at("giveaway_col_joined", {}, "Confirmed")}</th>
          <th>{at("giveaway_col_access", {}, "Access")}</th>
          <th>{at("giveaway_col_status", {}, "Status")}</th>
          <th>{at("giveaway_col_breakdown", {}, "Breakdown")}</th>
          <th>{at("giveaway_col_tickets", {}, "Tickets")}</th>
        </tr>
      </thead>
      <tbody>
        {#each filteredParticipants as item (item.user_id)}
          <tr>
            <td>
              <AdminEntityLink
                label={item.username
                  ? `@${item.username}`
                  : `ID ${item.telegram_id ?? item.user_id}`}
                onclick={() => onOpenUserCard(item.user_id)}
              />
            </td>
            <td><code>{item.masked_participant}</code></td>
            <td>{fmtDate(item.joined_at)}</td>
            <td>
              <AdminBadge variant={accessBadgeVariant(item.active_access_status)}>
                {accessLabel(item.active_access_status)}
              </AdminBadge>
            </td>
            <td>
              {#if item.eligible}
                <AdminBadge variant="success">{at("giveaway_eligible", {}, "Eligible")}</AdminBadge>
              {:else}
                <AdminBadge variant="danger" title={item.disqualification_reason}>
                  {at("giveaway_disqualified", {}, "Not eligible")}
                </AdminBadge>
              {/if}
            </td>
            <td class="giveaway-breakdown-cell">
              {item.base_tickets} + {item.payment_tickets} + {item.referral_tickets}
            </td>
            <td class="giveaway-tickets-cell">
              <strong>{item.total_tickets}</strong>
              <small>{ticketRangeLabel(item)}</small>
            </td>
          </tr>
        {/each}
      </tbody>
    </AdminTable>
  {/if}
</AdminDashboardStack>

<style>
  .giveaway-status-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding: 12px 14px;
    border-radius: 12px;
    border: 1px solid var(--admin-border);
    background: var(--admin-surface);
  }
  .giveaway-status-text {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 13px;
    color: var(--admin-muted);
  }
  .giveaway-breakdown-cell,
  .giveaway-tickets-cell {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .giveaway-tickets-cell {
    display: flex;
    align-items: baseline;
    gap: 8px;
  }
  .giveaway-tickets-cell small {
    color: var(--admin-muted);
    font-size: 12px;
  }
</style>
