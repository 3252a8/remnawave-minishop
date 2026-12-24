<script lang="ts">
  import * as Card from "$components/ui/card/index.js";
  import { X } from "$components/ui/icons.js";
  import { AdminButton, AdminChartSkeleton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { ChartRange, ChartRangeBounds } from "$lib/admin/chartRange.svelte";
  import { fmtPercent } from "$lib/admin/format.js";
  import { lastAudienceCounts, type RevenuePoint } from "$lib/admin/revenueSeriesAgg";
  import StatsChartPanel from "./StatsChartPanel.svelte";

  const PLOT_HEIGHT = 204;

  type Props = {
    at: TranslateFn;
    currentLang: string;
    range: ChartRange;
    bounds: ChartRangeBounds | null;
    /** Daily counts inside the chosen period. */
    selected: RevenuePoint[];
    daysAvailable: number;
    /** The part of the audience on the chart; empty for everyone. */
    segmentLabel: string;
    onReset: () => void;
  };
  let { at, currentLang, range, bounds, selected, daysAvailable, segmentLabel, onReset }: Props =
    $props();

  const series = $derived(lastAudienceCounts(selected, range.granularity));
  const countFormat = $derived(new Intl.NumberFormat(currentLang, { maximumFractionDigits: 0 }));

  function shareOfAudience(point: RevenuePoint): string {
    if (!segmentLabel || !point.total) return "";
    return at("stats_audience_share_value", {
      share: fmtPercent(point.amount / point.total),
      total: countFormat.format(point.total),
    });
  }
</script>

<Card.Content>
  <StatsChartPanel
    chartId="audience"
    {at}
    {currentLang}
    {range}
    {bounds}
    title={at("stats_audience_history")}
    subtitle={at("stats_audience_history_hint")}
    {daysAvailable}
    bucketCount={series.length}
    hasValues={series.length > 0}
    emptyLabel={at("stats_audience_empty")}
    periodAriaLabel={at("stats_audience_period")}
    granularityAriaLabel={at("stats_audience_step")}
    plotHeight={PLOT_HEIGHT}
  >
    {#snippet filter()}
      {#if segmentLabel}
        <AdminButton
          size="sm"
          class="admin-revenue-chart-filter"
          data-stats-audience-reset
          aria-label={at("stats_audience_reset", { label: segmentLabel })}
          onclick={onReset}
        >
          <span>{segmentLabel}</span>
          <X size={12} aria-hidden="true" />
        </AdminButton>
      {/if}
    {/snippet}
    {#snippet chart()}
      {#await import("$components/patterns/admin/AdminRevenueChart.svelte")}
        <AdminChartSkeleton plotHeight={PLOT_HEIGHT} />
      {:then module}
        <module.default
          {series}
          plotHeight={PLOT_HEIGHT}
          granularity={range.granularity}
          locale={currentLang}
          integer
          fmtMoney={(value) => countFormat.format(value)}
          legendTimeLabel={at("stats_revenue_chart_uplot_time")}
          legendValueLabel={segmentLabel || at("stats_label_active_subs")}
          legendDeltaLabel={at("stats_revenue_chart_uplot_delta")}
          legendDetailLabel={at("stats_audience_share")}
          fmtDetail={shareOfAudience}
        />
      {/await}
    {/snippet}
  </StatsChartPanel>
</Card.Content>
