<script lang="ts">
  import { TrendingDown, TrendingUp } from "$components/ui/icons.js";
  import Badge from "$components/ui/badge.svelte";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { growthBadgeVariant, type AdminStats } from "$lib/admin/statsDerivations";

  // What the shop earned over the fixed periods: one row per period instead of a tile each,
  // so the same figure of two periods is compared by eye.
  let {
    financial,
    growthPct,
    at,
    money,
  }: {
    financial: AdminStats["financial"];
    /** The last seven days against the seven before them. */
    growthPct: number | null;
    at: TranslateFn;
    money: (value: unknown) => string;
  } = $props();

  const rows = $derived([
    {
      id: "week",
      label: at("stats_period_7_days"),
      gross: financial.week_revenue,
      fees: financial.week_fees,
    },
    {
      id: "month",
      label: at("stats_period_30_days"),
      gross: financial.month_revenue,
      fees: financial.month_fees,
    },
    {
      id: "all",
      label: at("stats_label_all_time"),
      gross: financial.all_time_revenue,
      fees: financial.all_time_fees,
    },
  ]);
  const sum = (value: unknown) => Number(value) || 0;
</script>

<table class="revenue-periods" aria-label={at("stats_periods_title")}>
  <thead>
    <tr>
      <th scope="col">{at("stats_period")}</th>
      <th scope="col">{at("stats_revenue_net_short")}</th>
      <th scope="col">{at("stats_revenue_fees_label")}</th>
      <th scope="col" class="revenue-periods-gross">{at("stats_revenue_gross_label")}</th>
    </tr>
  </thead>
  <tbody>
    {#each rows as row (row.id)}
      <tr data-revenue-period={row.id}>
        <th scope="row">
          <span class="revenue-periods-label">
            {row.label}
            {#if row.id === "week" && growthPct !== null}
              <Badge variant={growthBadgeVariant(growthPct)} title={at("stats_growth_hint")}>
                {#if growthPct >= 0}<TrendingUp size={12} />{:else}<TrendingDown size={12} />{/if}
                {growthPct > 0 ? "+" : ""}{growthPct.toFixed(1)}%
              </Badge>
            {/if}
          </span>
        </th>
        <td>{money(sum(row.gross) - sum(row.fees))}</td>
        <td>{money(sum(row.fees))}</td>
        <td class="revenue-periods-gross">{money(sum(row.gross))}</td>
      </tr>
    {/each}
  </tbody>
</table>

<style>
  .revenue-periods {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  .revenue-periods :is(th, td) {
    padding: 9px 0 9px 12px;
    border-bottom: 1px solid var(--admin-border);
    font-weight: 400;
    text-align: end;
    white-space: nowrap;
  }

  .revenue-periods :is(th, td):first-child {
    padding-inline-start: 0;
    text-align: start;
  }

  .revenue-periods thead th {
    color: var(--admin-muted);
    font-size: 12px;
  }

  .revenue-periods tbody tr:last-child > * {
    border-bottom: 0;
  }

  .revenue-periods td {
    color: var(--admin-muted);
  }

  .revenue-periods td:nth-child(2) {
    color: var(--admin-text);
    font-weight: 650;
  }

  .revenue-periods-label {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
  }

  /* A phone has room for the figure people look for and what was taken from it. */
  @media (max-width: 560px) {
    .revenue-periods-gross {
      display: none;
    }
  }
</style>
