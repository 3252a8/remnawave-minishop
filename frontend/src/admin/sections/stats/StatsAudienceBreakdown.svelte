<script module lang="ts">
  import type { AudienceSegment } from "$lib/admin/audienceBreakdown";
  import type { ActiveTariff } from "$lib/admin/subscriptionPlans";

  export type AudienceCard = {
    /** Null is the whole audience. */
    segment: AudienceSegment | null;
    label: string;
    count: number;
    /** Set for tariffs, so the card can show the catalog status and key. */
    plan?: ActiveTariff;
    /** Opens the list of these users. */
    open: () => void;
  };
</script>

<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import * as Card from "$components/ui/card/index.js";
  import {
    AdminBadge,
    AdminButton,
    AdminChartEmptyState,
    AdminRevenueTabs,
    AdminSubscriptionPlan,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { AudienceView } from "$lib/admin/audienceBreakdown";
  import { fmtPercent } from "$lib/admin/format.js";

  type Props = {
    at: TranslateFn;
    currentLang?: string;
    view: AudienceView;
    cards: AudienceCard[];
    picked: AudienceSegment | null;
    hint: string;
    onPick: (segment: AudienceSegment | null) => void;
    onOpenAll: () => void;
    onViewChange: (view: AudienceView) => void;
  };
  let {
    at,
    currentLang = "en",
    view,
    cards,
    picked,
    hint,
    onPick,
    onOpenAll,
    onViewChange,
  }: Props = $props();

  const visibleLimit = 6;
  let expanded = $state(false);
  const total = $derived(cards.reduce((sum, card) => sum + card.count, 0));
  const everyone: AudienceCard = $derived({
    segment: null,
    label: at("stats_audience_all"),
    count: total,
    open: onOpenAll,
  });
  const collapsible = $derived(cards.length > visibleLimit);
  const visible = $derived([everyone, ...(expanded ? cards : cards.slice(0, visibleLimit))]);
  const hiddenCount = $derived(Math.max(0, cards.length - visibleLimit));
</script>

<section class="admin-stats-tariffs" aria-label={at("stats_audience_breakdown")}>
  <Card.Header class="admin-cn-card-header--lead admin-tariff-distribution-head">
    <Card.Title class="admin-cn-card-title--section admin-tariff-distribution-title">
      {at("stats_audience_breakdown")}
      <AdminBadge>{total}</AdminBadge>
    </Card.Title>
    <Card.Description>{hint}</Card.Description>
    <Card.Action>
      <AdminRevenueTabs
        value={view}
        items={[
          { value: "type", label: at("stats_audience_view_type") },
          { value: "tariff", label: at("stats_audience_view_tariff") },
          { value: "source", label: at("stats_audience_view_source") },
        ]}
        ariaLabel={at("stats_audience_view")}
        onValueChange={(value) =>
          onViewChange(value === "type" || value === "source" ? value : "tariff")}
      />
    </Card.Action>
  </Card.Header>
  <Card.Content class="admin-tariff-distribution-content">
    {#if total > 0}
      <div class="admin-tariff-distribution">
        {#each visible as card (card.segment ?? "all")}
          {const active = $derived(card.segment === picked)}
          <div class={["admin-tariff-distribution-row", { "is-active": active }]}>
            <button
              type="button"
              class="admin-tariff-distribution-pick"
              data-stats-audience-segment={card.segment ?? "all"}
              aria-pressed={active}
              aria-label={at("stats_audience_pick", { label: card.label, count: card.count })}
              onclick={() => onPick(active ? null : card.segment)}
            >
              {#if card.plan}
                <AdminSubscriptionPlan
                  plan={{ ...card.plan, is_active: true }}
                  {at}
                  {currentLang}
                  showActivity={false}
                  showKey={cards.some(
                    (other) => other.segment !== card.segment && other.label === card.label
                  )}
                />
              {:else if card.segment === "trial"}
                <span><AdminBadge variant="warning" wrap>{card.label}</AdminBadge></span>
              {:else}
                <span class="admin-tariff-distribution-name">{card.label}</span>
              {/if}
              <span class="admin-tariff-distribution-number"
                ><strong>{card.count}</strong><span>{fmtPercent(card.count / total)}</span></span
              >
              <span class="admin-tariff-distribution-track" aria-hidden="true"
                ><span style:width={`${(card.count / total) * 100}%`}></span></span
              >
            </button>
            <AdminButton
              variant="ghost"
              size="icon"
              class="admin-tariff-distribution-open"
              data-admin-tariff-filter={card.segment ?? "all"}
              title={at("stats_audience_open_list")}
              aria-label={at(
                "stats_tariffs_open",
                { label: card.label, count: card.count },
                "Show active users: {label}, {count}"
              )}
              onclick={card.open}
            >
              <ArrowRight size={16} aria-hidden="true" />
            </AdminButton>
          </div>
        {/each}
      </div>
    {:else}
      <AdminChartEmptyState
        label={at("stats_tariffs_empty", {}, "No active subscriptions")}
        plotHeight={48}
      />
    {/if}
    {#if total > 0 && collapsible}
      <AdminButton
        variant="ghost"
        class="admin-tariff-distribution-toggle"
        aria-expanded={expanded}
        onclick={() => (expanded = !expanded)}
      >
        {expanded
          ? at("stats_tariffs_collapse", {}, "Show fewer")
          : at("stats_tariffs_show_all", { count: hiddenCount }, "Show all (+{count})")}
      </AdminButton>
    {/if}
  </Card.Content>
</section>

<style>
  .admin-stats-tariffs {
    border-top: 1px solid var(--admin-border);
    padding-top: 12px;
  }
  :global(.admin-tariff-distribution-title) {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  :global(.admin-tariff-distribution-content) {
    display: grid;
    gap: 8px;
    padding-block: 12px;
  }
  .admin-tariff-distribution {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 220px), 1fr));
    gap: 8px;
  }
  .admin-tariff-distribution-row {
    display: flex;
    min-width: 0;
    min-height: 52px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    overflow: hidden;
  }
  .admin-tariff-distribution-row:hover {
    border-color: var(--admin-muted);
  }
  .admin-tariff-distribution-row.is-active {
    border-color: color-mix(in srgb, var(--accent) 70%, var(--admin-border));
    background: color-mix(in srgb, var(--accent) 8%, var(--admin-surface));
  }
  .admin-tariff-distribution-pick {
    display: grid;
    flex: 1 1 auto;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    align-content: center;
    gap: 6px 10px;
    min-width: 0;
    padding: 8px 4px 8px 10px;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    overflow-wrap: anywhere;
    cursor: pointer;
  }
  .admin-tariff-distribution-pick:hover {
    background: var(--admin-surface-2);
  }
  .is-active .admin-tariff-distribution-pick:hover {
    background: transparent;
  }
  .admin-tariff-distribution-pick:focus-visible {
    outline: 2px solid var(--admin-ring);
    outline-offset: -3px;
    border-radius: 10px;
  }
  .admin-tariff-distribution-row :global(.admin-tariff-distribution-open.admin-btn) {
    flex: 0 0 36px;
    width: 36px;
    height: auto;
    border: 0;
    border-radius: 0;
  }
  .admin-tariff-distribution-name {
    font-size: 12px;
    font-weight: 650;
  }
  .admin-tariff-distribution-number {
    display: flex;
    align-items: baseline;
    gap: 8px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .admin-tariff-distribution-number strong {
    font-size: 15px;
    font-weight: 700;
  }
  .admin-tariff-distribution-number > span {
    min-width: 4ch;
    color: var(--admin-muted);
    font-size: 11px;
    text-align: right;
  }
  .admin-tariff-distribution-track {
    grid-column: 1 / -1;
    height: 3px;
    overflow: hidden;
    border-radius: 999px;
    background: color-mix(in srgb, var(--admin-muted) 15%, transparent);
  }
  .admin-tariff-distribution-track > span {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: var(--accent);
  }
  :global(.admin-tariff-distribution-toggle) {
    justify-self: start;
  }

  /* Phones: two columns keep the cards on one screen with the chart they control. */
  @media (max-width: 640px) {
    :global(.admin-tariff-distribution-head) {
      grid-template-columns: minmax(0, 1fr);
      grid-template-rows: none;
      gap: 8px;
    }
    :global(.admin-tariff-distribution-head > [data-slot="card-action"]) {
      grid-column: 1;
      grid-row: 2;
      justify-self: stretch;
    }
    :global(.admin-tariff-distribution-head > [data-slot="card-description"]) {
      grid-row: 3;
    }
    :global(.admin-tariff-distribution-head .admin-revenue-period) {
      display: flex;
    }
    :global(.admin-tariff-distribution-head .admin-revenue-period-btn) {
      flex: 1 1 0;
      min-height: 32px;
    }
    .admin-tariff-distribution {
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 140px), 1fr));
    }
    .admin-tariff-distribution-pick {
      grid-template-columns: minmax(0, 1fr);
      gap: 5px;
    }
    .admin-tariff-distribution-row :global(.admin-tariff-distribution-open.admin-btn) {
      flex-basis: 44px;
      width: 44px;
    }
  }
</style>
