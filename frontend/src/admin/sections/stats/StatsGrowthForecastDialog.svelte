<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import Dialog from "$components/ui/dialog.svelte";
  import type { GrowthForecast } from "$lib/admin/growthForecast";
  import { fmtPercent } from "$lib/admin/format.js";

  type Props = { at: TranslateFn; forecast: GrowthForecast; fmtCount: (value: number) => string };
  let { at, forecast, fmtCount }: Props = $props();
  let open = $state(false);
  const end = $derived(forecast.days[forecast.days.length - 1]);
</script>

{#snippet row(label: string, value: string)}
  <div>
    <dt>{label}</dt>
    <dd>{value}</dd>
  </div>
{/snippet}

<AdminButton size="sm" variant="ghost" class="admin-growth-how" onclick={() => (open = true)}
  >{at("stats_forecast_assumptions")}</AdminButton
>
{#if open}
  <Dialog
    open
    title={at("stats_growth_title")}
    closeLabel={at("close")}
    onclose={() => (open = false)}
    portal
  >
    <div class="growth">
      <p>{at("stats_growth_method")}</p>
      <dl>
        {@render row(at("stats_growth_now"), fmtCount(forecast.now))}
        {@render row(at("stats_growth_before"), fmtCount(forecast.before))}
        {@render row(at("stats_growth_after"), `≈ ${fmtCount(end.amount)}`)}
        {@render row(at("stats_growth_likely"), `${fmtCount(end.low)}–${fmtCount(end.high)}`)}
      </dl>
      <section>
        <h3>{at("stats_growth_errors")}</h3>
        <dl>
          {@render row(at("stats_growth_error_typical"), fmtPercent(forecast.typicalError, 0))}
          {@render row(at("stats_growth_error_wide"), fmtPercent(forecast.wideError, 0))}
        </dl>
      </section>
      <p>{at("stats_growth_limits")}</p>
    </div>
  </Dialog>
{/if}

<style>
  .growth,
  .growth dl,
  .growth section {
    display: grid;
    gap: 10px;
    min-width: 0;
    margin: 0;
  }
  .growth {
    gap: 16px;
    font-size: 14px;
    line-height: 1.45;
  }
  .growth :is(p, h3, dd) {
    margin: 0;
  }
  .growth :is(p, dt) {
    color: var(--admin-muted);
  }
  .growth section {
    border-block-start: 1px solid var(--admin-border);
    padding-block-start: 16px;
  }
  .growth h3 {
    font-size: 15px;
    font-weight: 650;
  }
  .growth dl div {
    display: flex;
    justify-content: space-between;
    gap: 16px;
  }
  .growth dd {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
</style>
