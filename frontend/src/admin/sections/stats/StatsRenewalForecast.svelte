<script lang="ts">
  import { fmtMoney } from "$lib/admin/format";
  import type { components } from "$lib/api/openapi.generated";
  import { AdminButton, AdminKpiTile } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";

  type Props = {
    forecast?: components["schemas"]["AdminRenewalForecastOut"] | null;
    at: (key: string, params?: Record<string, unknown>) => string;
    currentLang: string;
  };
  let { forecast: snapshot, at, currentLang }: Props = $props();
  let expanded = $state(false);

  // An older API can still return a gross forecast during a rolling update.
  const forecast = $derived(
    snapshot?.months.length && snapshot.months.every((item) => item.total != null) ? snapshot : null
  );
  const expectedKinds = ["automatic", "manual"] as const;

  const labels = $derived({
    automatic: at("stats_forecast_automatic"),
    manual: at("stats_forecast_manual"),
  });
  const month = $derived(new Intl.DateTimeFormat(currentLang, { month: "long", timeZone: "UTC" }));
  const currency = $derived(forecast?.currency ?? "RUB");
  const money = (value: unknown) => fmtMoney(value, currency);
  const monthName = (value: string) => month.format(new Date(value + "T00:00:00Z"));
  const skipped = $derived(
    [
      { label: at("stats_forecast_other_currency"), count: forecast?.other_currency ?? 0 },
      { label: at("stats_forecast_unknown"), count: forecast?.unknown ?? 0 },
    ].filter((item) => item.count > 0)
  );
</script>

{#snippet row(label: string, value: string)}
  <div class="row">
    <dt>{label}</dt>
    <dd>{value}</dd>
  </div>
{/snippet}

<AdminKpiTile label={at("stats_renewal_forecast")} class="admin-revenue-kpi forecast-tile">
  {#if forecast}
    <dl class="admin-revenue-breakdown forecast-months">
      {#each forecast.months as item (item.month)}
        <div>
          <dt>{monthName(item.month)}</dt>
          <dd>{money(item.total)}</dd>
        </div>
        {#if Number(item.received) > 0}
          <div class="forecast-part">
            <dt>{at("stats_forecast_received")}</dt>
            <dd>{money(item.received)}</dd>
          </div>
          <div class="forecast-part forecast-part--last">
            <dt>{at("stats_forecast_expected")}</dt>
            <dd>{money(item.external)}</dd>
          </div>
        {/if}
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
      <p class="note">{at("stats_forecast_scenario")}</p>
      {#each forecast.months as item (item.month)}
        <section>
          <h3 class="row month">
            <span>{monthName(item.month)}</span>
            <span>{money(item.total)}</span>
          </h3>
          <dl>
            {#if Number(item.received) > 0}
              {@render row(at("stats_forecast_received"), money(item.received))}
            {/if}
            {#each expectedKinds as kind (kind)}
              {@render row(labels[kind], money(item[kind]))}
            {/each}
          </dl>
          {#if Number(item.fees) > 0}
            <p class="note">{at("stats_forecast_fees", { amount: money(item.fees) })}</p>
          {/if}
          {#if Number(item.balance) > 0}
            <p class="note">{at("stats_forecast_balance", { amount: money(item.balance) })}</p>
          {/if}
        </section>
      {/each}
      {#if forecast.rolling?.length}
        <section>
          <h3>{at("stats_forecast_upcoming")}</h3>
          <dl>
            {#each forecast.rolling as item (item.days)}
              {@render row(at("stats_forecast_window", { days: item.days }), money(item.external))}
            {/each}
          </dl>
        </section>
      {/if}
      {#if forecast.history?.length}
        <section>
          <h3 id="forecast-history">{at("stats_forecast_history")}</h3>
          <table aria-labelledby="forecast-history">
            <thead>
              <tr>
                <th scope="col">{at("stats_forecast_month")}</th>
                <th scope="col">{at("stats_forecast_was_expected")}</th>
                <th scope="col">{at("stats_forecast_received")}</th>
              </tr>
            </thead>
            <tbody>
              {#each forecast.history as item (item.month)}
                <tr>
                  <th scope="row">{monthName(item.month)}</th>
                  <td>{money(item.expected)}</td>
                  <td>{money(item.received)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="note">{at("stats_forecast_history_note")}</p>
        </section>
      {/if}
      {#if skipped.length}
        <section>
          <h3>{at("stats_forecast_skipped")}</h3>
          <dl>
            {#each skipped as item (item.label)}
              {@render row(item.label, String(item.count))}
            {/each}
          </dl>
        </section>
      {/if}
    </div>
  </Dialog>
{/if}

<style>
  .forecast,
  .forecast section,
  .forecast dl {
    display: grid;
    min-width: 0;
  }
  .forecast {
    gap: 16px;
    font-size: 14px;
    line-height: 1.4;
  }
  .forecast section {
    gap: 10px;
    border-block-start: 1px solid var(--admin-border);
    padding-block-start: 16px;
  }
  .forecast dl {
    gap: 8px;
  }
  .forecast :is(h3, p, dl, dd) {
    margin: 0;
  }
  .forecast h3 {
    font-size: 15px;
    font-weight: 650;
  }
  .forecast :is(dt, .note) {
    color: var(--admin-muted);
  }
  .forecast .note {
    font-size: 13px;
  }
  .forecast table {
    width: 100%;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }
  .forecast :is(th, td) {
    padding: 0 0 8px 12px;
    text-align: end;
    white-space: nowrap;
  }
  .forecast :is(th, td):first-child {
    padding-inline-start: 0;
    text-align: start;
  }
  .forecast tbody tr:last-child > * {
    padding-block-end: 0;
  }
  .forecast th {
    color: var(--admin-muted);
    font-weight: 400;
  }
  .forecast thead th {
    font-size: 13px;
  }
  .row {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    align-items: baseline;
  }
  .row > :last-child {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  /* Month names start with a capital letter in the tile and in the dialog alike. */
  .month > :first-child,
  .forecast tbody th,
  .forecast-months > :not(.forecast-part) dt {
    text-transform: capitalize;
  }
  /* The parts of a month stay under it, apart from the next month. */
  .forecast-months > .forecast-part {
    padding-inline-start: 12px;
    font-size: 12px;
  }
  .forecast-months > .forecast-part dd {
    font-weight: 500;
  }
  .forecast-months > .forecast-part--last {
    margin-block-end: 8px;
  }
  /* The details link lines up with the month labels instead of the button padding. */
  :global(.forecast-tile .forecast-details) {
    justify-self: start;
    margin-inline-start: -11px;
  }
</style>
