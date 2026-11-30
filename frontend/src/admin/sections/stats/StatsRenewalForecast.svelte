<script lang="ts">
  import { fmtMoney } from "$lib/admin/format";
  import type { components } from "$lib/api/openapi.generated";
  import { AdminButton, AdminKpiTile } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";

  let {
    forecast,
    at,
    currentLang,
  }: {
    forecast?: components["schemas"]["AdminRenewalForecastOut"] | null;
    at: (key: string, params?: Record<string, unknown>) => string;
    currentLang: string;
  } = $props();
  let expanded = $state(false);

  const labels = $derived({
    automatic: at("stats_forecast_automatic"),
    manual: at("stats_forecast_manual"),
    balance: at("stats_forecast_balance"),
  });
  const month = $derived(new Intl.DateTimeFormat(currentLang, { month: "long", timeZone: "UTC" }));
  const currency = $derived(forecast?.currency ?? "RUB");
  const monthName = (value: string) => month.format(new Date(value + "T00:00:00Z"));
</script>

<AdminKpiTile label={at("stats_renewal_forecast")} class="admin-revenue-kpi forecast-tile">
  {#if forecast}
    <dl class="admin-revenue-breakdown forecast-months">
      {#each forecast.months as item (item.month)}
        <div>
          <dt>{monthName(item.month)}</dt>
          <dd>{fmtMoney(item.external, currency)}</dd>
        </div>
      {/each}
    </dl>
    <AdminButton
      size="sm"
      variant="ghost"
      class="forecast-details"
      onclick={() => (expanded = true)}>{at("stats_forecast_assumptions")}</AdminButton
    >
  {:else}
    <span>{at("stats_forecast_pending")}</span>
  {/if}
</AdminKpiTile>

{#if forecast && expanded}
  <Dialog
    open
    title={at("stats_renewal_forecast")}
    closeLabel={at("close")}
    onclose={() => (expanded = false)}
    portal
  >
    <div class="forecast">
      <p>{at("stats_forecast_scenario")}</p>
      {#each forecast.rolling ?? [] as item (item.days)}
        <div class="row">
          <span>{at("stats_forecast_window", { days: item.days })}</span>
          <b>{fmtMoney(item.external, currency)}</b>
        </div>
      {/each}
      {#each forecast.months as item (item.month)}
        <h3>{monthName(item.month)}</h3>
        {#each ["automatic", "manual", "balance"] as kind (kind)}
          <div class="row"
            ><span>{labels[kind as keyof typeof labels]}</span>
            <span>{fmtMoney(item[kind as "automatic" | "manual" | "balance"], currency)}</span></div
          >
        {/each}
      {/each}
      <p
        >{at("stats_forecast_coverage", {
          other: forecast.other_currency,
          unknown: forecast.unknown,
        })}</p
      >
    </div>
  </Dialog>
{/if}

<style>
  .forecast {
    display: grid;
    gap: 0.6rem;
    min-width: 0;
    font-size: 0.9rem;
  }
  .row {
    display: flex;
    justify-content: space-between;
    gap: 0.65rem;
    align-items: baseline;
  }
  .row b {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .forecast h3,
  .forecast p {
    margin: 0;
  }
  .forecast h3 {
    text-transform: capitalize;
    font-size: 1rem;
    margin-block-start: 0.4rem;
  }
  /* Month names start with a capital letter in the tile and in the dialog alike. */
  .forecast-months dt {
    text-transform: capitalize;
  }
  /* The details link lines up with the month labels instead of the button padding. */
  :global(.forecast-tile .forecast-details) {
    justify-self: start;
    margin-inline-start: -11px;
  }
</style>
