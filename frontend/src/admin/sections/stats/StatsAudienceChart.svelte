<script lang="ts">
  import * as Card from "$components/ui/card/index.js";
  import { AdminChartSkeleton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { ChartRange, chartRangeBounds } from "$lib/admin/chartRange.svelte";
  import { lastAudienceCounts } from "$lib/admin/revenueSeriesAgg";
  import StatsChartPanel from "./StatsChartPanel.svelte";

  const PLOT_HEIGHT = 204;

  type Props = {
    rows: { date: string; total: number }[];
    currentLang: string;
    at: TranslateFn;
  };
  let { rows, currentLang, at }: Props = $props();

  const range = new ChartRange(30);
  const counts = $derived(rows.map((row) => ({ date: row.date, amount: row.total })));
  const bounds = $derived(chartRangeBounds(counts));
  const selected = $derived(range.select(counts, bounds));
  const series = $derived(lastAudienceCounts(selected, range.granularity));
  const countFormat = $derived(new Intl.NumberFormat(currentLang, { maximumFractionDigits: 0 }));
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
    daysAvailable={counts.length}
    bucketCount={series.length}
    hasValues={series.length > 0}
    emptyLabel={at("stats_audience_empty")}
    periodAriaLabel={at("stats_audience_period")}
    granularityAriaLabel={at("stats_audience_step")}
    plotHeight={PLOT_HEIGHT}
  >
    {#snippet chart()}
      {#await import("$components/patterns/admin/AdminRevenueChart.svelte")}
        <AdminChartSkeleton plotHeight={PLOT_HEIGHT} />
      {:then module}
        <module.default
          {series}
          plotHeight={PLOT_HEIGHT}
          granularity={range.granularity}
          locale={currentLang}
          fmtMoney={(value) => countFormat.format(value)}
          legendTimeLabel={at("stats_revenue_chart_uplot_time")}
          legendValueLabel={at("stats_label_active_subs")}
          legendDeltaLabel={at("stats_revenue_chart_uplot_delta")}
        />
      {/await}
    {/snippet}
  </StatsChartPanel>
</Card.Content>
