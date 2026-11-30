<script lang="ts">
  import * as Card from "$components/ui/card/index.js";
  import {
    AdminChartEmptyState,
    AdminChartSkeleton,
    AdminRevenueTabs,
  } from "$components/patterns/admin/index.js";
  import {
    filterRevenueByPreset,
    isRevenueGranularity,
    isRevenuePreset,
    lastAudienceCounts,
    type RevenueGranularity,
    type RevenuePreset,
  } from "$lib/admin/revenueSeriesAgg";

  type Props = {
    rows: { date: string; total: number }[];
    currentLang: string;
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  };
  let { rows, currentLang, at }: Props = $props();
  let period = $state<RevenuePreset>(30);
  let step = $state<RevenueGranularity>("day");
  const counts = $derived(rows.map((row) => ({ date: row.date, amount: row.total })));
  const series = $derived(lastAudienceCounts(filterRevenueByPreset(counts, period), step));
  const countFormat = $derived(new Intl.NumberFormat(currentLang, { maximumFractionDigits: 0 }));
</script>

<Card.Header class="admin-cn-card-header--lead">
  <Card.Title class="admin-cn-card-title--section">{at("stats_audience_history")}</Card.Title>
</Card.Header>
<Card.Content>
  <div class="audience-controls">
    <AdminRevenueTabs
      value={String(period)}
      items={["7", "30", "90", "all"].map((value) => ({
        value,
        label: at(`stats_revenue_period_${value}`),
      }))}
      ariaLabel={at("stats_audience_period")}
      onValueChange={(value) => {
        if (isRevenuePreset(value))
          period = value === "all" ? "all" : (Number(value) as RevenuePreset);
      }}
    />
    <AdminRevenueTabs
      value={step}
      variant="granularity"
      items={["day", "week", "month"].map((value) => ({
        value,
        label: at(`stats_revenue_granularity_${value}`),
      }))}
      ariaLabel={at("stats_audience_step")}
      onValueChange={(value) => {
        if (isRevenueGranularity(value)) step = value;
      }}
    />
  </div>
  {#if series.length}
    {#await import("$components/patterns/admin/AdminRevenueChart.svelte")}
      <AdminChartSkeleton plotHeight={204} />
    {:then chart}
      <chart.default
        {series}
        granularity={step}
        locale={currentLang}
        fmtMoney={(value) => countFormat.format(value)}
        legendTimeLabel={at("stats_revenue_chart_uplot_time")}
        legendValueLabel={at("stats_label_active_subs")}
        legendDeltaLabel={at("stats_revenue_chart_uplot_delta")}
      />
    {/await}
  {:else}
    <AdminChartEmptyState label={at("stats_audience_empty")} plotHeight={204} />
  {/if}
</Card.Content>

<style>
  .audience-controls {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 12px;
  }
</style>
