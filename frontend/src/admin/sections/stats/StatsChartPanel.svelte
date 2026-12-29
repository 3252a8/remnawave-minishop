<script lang="ts">
  import type { Snippet } from "svelte";
  import {
    AdminChartEmptyState,
    AdminRevenueCustomRangePopover,
    AdminRevenueTabs,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { ChartRange, ChartRangeBounds } from "$lib/admin/chartRange.svelte";
  import { REVENUE_GRANULARITIES, REVENUE_PRESETS } from "$lib/admin/revenueSeriesAgg";

  type Props = {
    /** Names the chart for tests and styles: data-stats-chart="revenue" | "audience". */
    chartId: string;
    at: TranslateFn;
    currentLang: string;
    range: ChartRange;
    title: string;
    subtitle: string;
    bounds: ChartRangeBounds | null;
    /** Recorded days, for the "only N days available" note. */
    daysAvailable: number;
    /** Points drawn after grouping by the chosen step. */
    bucketCount: number;
    hasValues: boolean;
    emptyLabel: string;
    periodAriaLabel: string;
    granularityAriaLabel: string;
    plotHeight?: number;
    /** What the chart is narrowed to, next to the title. */
    filter?: Snippet;
    /** Actions on the chart, in the row of the step. */
    tools?: Snippet;
    chart: Snippet;
  };

  let {
    chartId,
    at,
    currentLang,
    range,
    title,
    subtitle,
    bounds,
    daysAvailable,
    bucketCount,
    hasValues,
    emptyLabel,
    periodAriaLabel,
    granularityAriaLabel,
    plotHeight = 204,
    filter,
    tools,
    chart,
  }: Props = $props();

  const shortfall = $derived(range.shortfall(daysAvailable));
</script>

<!-- The dashboard chart head: title and unit on the left, the period presets and
     a custom range on the right, the step below. Every dashboard chart uses it. -->
<div class="admin-revenue-chart" data-stats-chart={chartId}>
  <div class="admin-revenue-chart-head">
    <div>
      {#if filter}
        <div class="admin-revenue-chart-heading">
          <div class="admin-revenue-chart-title">{title}</div>
          {@render filter()}
        </div>
      {:else}
        <div class="admin-revenue-chart-title">{title}</div>
      {/if}
      <p class="admin-revenue-chart-hint admin-muted">{subtitle}</p>
    </div>
    <div class="admin-revenue-chart-toolbar">
      <AdminRevenueTabs
        value={range.mode === "preset" ? String(range.preset) : ""}
        items={REVENUE_PRESETS.map((preset) => ({
          value: String(preset),
          label: at(
            `stats_revenue_period_${preset}`,
            {},
            preset === "all" ? "All time" : `${preset}d`
          ),
        }))}
        ariaLabel={periodAriaLabel}
        onValueChange={range.setPreset}
      />
      <AdminRevenueCustomRangePopover
        bind:open={range.popoverOpen}
        minIso={bounds?.min ?? ""}
        maxIso={bounds?.max ?? ""}
        committedFrom={range.custom?.from ?? ""}
        committedTo={range.custom?.to ?? ""}
        title={at("stats_revenue_custom_range_title", {}, "")}
        triggerLabel={at("stats_revenue_period_custom", {}, "Custom")}
        applyLabel={at("stats_revenue_custom_range_apply", {}, "Apply")}
        locale={currentLang}
        isActive={range.mode === "custom"}
        onApply={range.applyCustom}
      />
    </div>
  </div>
  {#snippet steps()}
    <AdminRevenueTabs
      value={range.granularity}
      items={REVENUE_GRANULARITIES.map((value) => ({
        value,
        label: at(`stats_revenue_granularity_${value}`, {}, value),
      }))}
      ariaLabel={granularityAriaLabel}
      variant="granularity"
      onValueChange={range.setGranularity}
    />
  {/snippet}
  {#if tools}
    <div class="admin-revenue-chart-steps">
      {@render steps()}
      <div class="admin-revenue-chart-tools">{@render tools()}</div>
    </div>
  {:else}
    {@render steps()}
  {/if}
  <p class="admin-revenue-chart-hint admin-muted">{at(range.hintKey, {}, "")}</p>
  {#if hasValues}
    <div class="admin-revenue-chart-meta admin-muted">
      {#if range.granularity !== "day"}
        <span>{at("stats_revenue_chart_bucket_count", { count: bucketCount }, "")}</span>
      {/if}
      {#if shortfall}
        <span>{at("stats_revenue_chart_days_available", { count: daysAvailable }, "")}</span>
      {:else if range.customDaySpan > 0}
        <span>{at("stats_revenue_chart_custom_span", { days: range.customDaySpan }, "")}</span>
      {/if}
    </div>
    <div class="admin-revenue-svg-frame admin-revenue-svg-frame--chart">
      {@render chart()}
    </div>
  {:else}
    <div class="admin-revenue-svg-frame admin-revenue-svg-frame--chart">
      <AdminChartEmptyState label={emptyLabel} {plotHeight} />
    </div>
  {/if}
</div>
