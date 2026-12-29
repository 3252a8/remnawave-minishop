<script lang="ts">
  import type { TranslateFn } from "$components/patterns/admin/types";
  import {
    audienceSeries,
    isSourceSegment,
    isTariffSegment,
    lastRestoredDay,
    type AudienceSegment,
    type AudienceSnapshot,
    type AudienceView,
  } from "$lib/admin/audienceBreakdown";
  import { ChartRange, chartRangeBounds } from "$lib/admin/chartRange.svelte";
  import { growthForecast } from "$lib/admin/growthForecast";
  import type { AdminStats } from "$lib/admin/statsDerivations";
  import {
    subscriptionPlanFilter,
    subscriptionPlanLabel,
    type ActiveTariff,
  } from "$lib/admin/subscriptionPlans";
  import { USER_SOURCES, userSourceLabel } from "$lib/admin/userSources";
  import type {
    UsersAdvancedFilters,
    UsersFilter,
    UsersTariffFilter,
  } from "$lib/admin/usersRouteFilters";
  import StatsAudienceBreakdown, { type AudienceCard } from "./StatsAudienceBreakdown.svelte";
  import StatsAudienceChart from "./StatsAudienceChart.svelte";

  type Props = {
    at: TranslateFn;
    currentLang: string;
    history: AudienceSnapshot[];
    users: AdminStats["users"];
    tariffs: ActiveTariff[];
    /** Users with an active subscription by where they came from. */
    sources: Record<string, number>;
    onOpenUsers: (
      filter: UsersFilter,
      tariffFilter?: UsersTariffFilter,
      advancedFilters?: UsersAdvancedFilters
    ) => void;
  };
  let { at, currentLang, history, users, tariffs, sources, onOpenUsers }: Props = $props();

  const range = new ChartRange(30);
  let view = $state<AudienceView>("tariff");
  let picked = $state<AudienceSegment | null>(null);

  const typeCards: AudienceCard[] = $derived([
    {
      segment: "paid",
      label: at("stats_audience_type_paid", {}, "Paid"),
      count: users.paid_subscriptions ?? 0,
      open: () => onOpenUsers("paid"),
    },
    {
      segment: "trial",
      label: at("stats_audience_type_trial", {}, "Trial"),
      count: users.trial_users ?? 0,
      open: () => onOpenUsers("trial"),
    },
    {
      segment: "free",
      label: at("stats_audience_type_free", {}, "Free"),
      count: users.free_subscription_users ?? 0,
      open: () => onOpenUsers("free"),
    },
  ]);
  const tariffCards: AudienceCard[] = $derived(
    tariffs
      .map((plan) => {
        const filter = subscriptionPlanFilter(plan);
        return {
          segment: filter as AudienceSegment,
          label: subscriptionPlanLabel(plan, currentLang, at),
          count: plan.active_users,
          plan,
          open: () => onOpenUsers("active_subscription", filter),
        };
      })
      .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, currentLang))
  );
  const sourceCards: AudienceCard[] = $derived(
    USER_SOURCES.map((source) => ({
      segment: `source:${source}` as const,
      label: userSourceLabel(at, source),
      count: sources[source] ?? 0,
      open: () => onOpenUsers("active_subscription", "all", { source }),
    }))
  );
  const cards = $derived(
    view === "type" ? typeCards : view === "tariff" ? tariffCards : sourceCards
  );
  // A refresh can drop the chosen tariff from the catalog; the chart then shows everyone.
  const activeCard = $derived(cards.find((card) => card.segment === picked) ?? null);
  const segment = $derived(activeCard?.segment ?? null);

  const days = $derived(audienceSeries(history, segment));
  const bounds = $derived(chartRangeBounds(days));
  const selected = $derived(range.select(days, bounds));

  // Paid users only: with trials the same calculation is off about twice as often.
  const paidForecast = $derived(growthForecast(audienceSeries(history, "paid")));
  let forecastWanted = $state(false);
  const forecast = $derived(
    range.granularity !== "year" && selected.at(-1)?.date === history.at(-1)?.date
      ? paidForecast
      : null
  );
  const forecastShown = $derived(forecastWanted && segment === "paid" && forecast !== null);

  function toggleForecast(): void {
    forecastWanted = !forecastShown;
    if (forecastWanted) {
      view = "type";
      picked = "paid";
    }
  }

  const restoredBreakdown = $derived(
    isTariffSegment(segment) ? "tariffs" : isSourceSegment(segment) ? "sources" : null
  );
  const restoredDay = $derived(
    restoredBreakdown
      ? lastRestoredDay(history, chartRangeBounds(selected), restoredBreakdown)
      : null
  );
  const dayFormat = $derived(
    new Intl.DateTimeFormat(currentLang.replaceAll("_", "-") || "en", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    })
  );

  function changeView(next: AudienceView): void {
    view = next;
    // Trials are the one segment the type and tariff views share.
    if (picked !== "trial" || next === "source") picked = null;
  }
</script>

<StatsAudienceChart
  {at}
  {currentLang}
  {range}
  {bounds}
  {selected}
  daysAvailable={days.length}
  segmentLabel={activeCard?.label ?? ""}
  onReset={() => (picked = null)}
  canForecast={paidForecast !== null}
  {forecast}
  {forecastShown}
  onForecast={toggleForecast}
/>
<StatsAudienceBreakdown
  {at}
  {view}
  {cards}
  {currentLang}
  picked={segment}
  hint={restoredDay
    ? restoredBreakdown === "sources"
      ? at("stats_audience_sources_restored", { date: dayFormat.format(new Date(restoredDay)) })
      : at("stats_audience_restored", { date: dayFormat.format(new Date(restoredDay)) })
    : at("stats_audience_breakdown_hint")}
  onPick={(next) => (picked = next)}
  onOpenAll={() => onOpenUsers("active_subscription")}
  onViewChange={changeView}
/>
