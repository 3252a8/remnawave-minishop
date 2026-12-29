<script lang="ts">
  import * as Card from "$components/ui/card/index.js";
  import { TrendingUp, X } from "$components/ui/icons.js";
  import { AdminButton, AdminChartSkeleton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { ChartRange, ChartRangeBounds } from "$lib/admin/chartRange.svelte";
  import { fmtPercent } from "$lib/admin/format.js";
  import { lastAudienceCounts, type RevenuePoint } from "$lib/admin/revenueSeriesAgg";
  import type { GrowthForecast } from "$lib/admin/growthForecast";
  import StatsChartPanel from "./StatsChartPanel.svelte";
  import StatsGrowthForecastDialog from "./StatsGrowthForecastDialog.svelte";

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
    /** Whether the shop has enough history for a forecast of paid users. */
    canForecast: boolean;
    /** Null when the period ends before today or the step is a year. */
    forecast: GrowthForecast | null;
    forecastShown: boolean;
    onForecast: () => void;
  };
  let {
    at,
    currentLang,
    range,
    bounds,
    selected,
    daysAvailable,
    segmentLabel,
    onReset,
    canForecast,
    forecast,
    forecastShown,
    onForecast,
  }: Props = $props();

  const recorded = $derived(lastAudienceCounts(selected, range.granularity));
  // The week or month of today stays recorded; the forecast begins with the next one.
  const ahead = $derived(
    forecastShown && forecast
      ? lastAudienceCounts(forecast.days, range.granularity).filter(
          (day) => day.date > (recorded.at(-1)?.date ?? "")
        )
      : []
  );
  const series = $derived([...recorded, ...ahead]);
  const countFormat = $derived(new Intl.NumberFormat(currentLang, { maximumFractionDigits: 0 }));

  function shareOfAudience(point: RevenuePoint): string {
    if (!segmentLabel || !point.total) return "";
    return at("stats_audience_share_value", {
      share: fmtPercent(point.amount / point.total),
      total: countFormat.format(point.total),
    });
  }
</script>

{#snippet growth()}
  <AdminButton
    size="sm"
    class="admin-growth-toggle"
    data-stats-audience-forecast
    aria-pressed={forecastShown}
    disabled={!forecast}
    title={at(forecast ? "stats_growth_hint" : "stats_growth_unavailable")}
    onclick={onForecast}
  >
    <TrendingUp size={14} aria-hidden="true" />
    <span>{at("stats_growth_button")}</span>
  </AdminButton>
  {#if forecastShown && forecast}
    <StatsGrowthForecastDialog {at} {forecast} fmtCount={(value) => countFormat.format(value)} />
  {/if}
{/snippet}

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
    bucketCount={recorded.length}
    hasValues={series.length > 0}
    emptyLabel={at("stats_audience_empty")}
    periodAriaLabel={at("stats_audience_period")}
    granularityAriaLabel={at("stats_audience_step")}
    plotHeight={PLOT_HEIGHT}
    tools={canForecast ? growth : undefined}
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
          forecastLabel={at("stats_growth_button")}
          rangeLabel={at("stats_growth_range")}
        />
      {/await}
    {/snippet}
  </StatsChartPanel>
</Card.Content>
