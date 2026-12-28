<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import type { HomeViewProps } from "../homeViews.js";
  import { givenFacts } from "./homeFacts.js";
  import { capital, dayText, homeSays, scaleTicks } from "./homeSays.js";

  // The date the subscription ends, over a scale of the paid period: the days gone, today,
  // the days left. In the last day the scale is that day, by the hour.
  let props: HomeViewProps = $props();
  const { home, language, action, renew } = $derived(props);
  const says = $derived(homeSays(props));
  const { t } = $derived(home);
  const active = $derived(Boolean(home.subscription.active));
  const ticks = $derived(says.span ? scaleTicks(says.span) : []);
  const now = $derived(ticks.findIndex((tick) => tick.kind === "now") / (ticks.length - 1 || 1));
  const lastDay = $derived(
    Boolean(says.span && active && says.span.end - says.span.now < 24 * 3_600_000)
  );
  const term = $derived(says.term?.word ? `${says.term.value} ${says.term.word}` : "");
  /** The headline: the date; without one, what is left; without that, the name. */
  const headline = $derived(
    says.date?.text || (says.forever ? says.end : capital(term)) || says.name
  );
  const under = $derived(
    [
      headline !== says.name && says.name,
      active && says.date && term && t("wa_home_term_more", { term }),
    ]
      .filter(Boolean)
      .join(", ")
  );
  const years = $derived(Boolean(says.span && says.span.end - says.span.now > 700 * 86_400_000));
  const label = (at: number) =>
    years ? String(new Date(at).getUTCFullYear()) : dayText(new Date(at), language, "short");
</script>

<div class="home-scale">
  <div class="home-scale-head">
    <div>
      <strong class={["home-scale-date", { "is-warn": says.care.soon }]}>
        {headline}
        {#if says.date?.year}<span>{says.date.year}</span>{/if}
      </strong>
      {#if under}<span class="home-note">{under}</span>{/if}
      {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
    </div>
    {@render action(true)}
  </div>
  <FactList items={givenFacts(says, props)} />
  {#if ticks.length}
    <div class={["home-ticks", { "is-warn": says.care.soon }]} aria-hidden="true">
      {#each ticks as tick, index (index)}<i data-tick={active ? tick.kind : "past"}></i>{/each}
    </div>
    <div class="home-marks" aria-hidden="true">
      {#if now > 0.34}<span>{label(ticks[0].at)}</span>{/if}
      {#if active}
        <b style:--at={now}>{t(lastDay ? "wa_home_now" : "wa_home_today")}</b>
      {/if}
      {#if says.day && (!active || now < 0.7)}<span class="is-end"
          >{label(ticks[ticks.length - 1].at)}</span
        >{/if}
    </div>
  {/if}
</div>
{@render renew()}
