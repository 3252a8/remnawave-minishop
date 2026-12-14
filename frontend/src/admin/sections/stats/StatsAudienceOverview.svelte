<script lang="ts">
  import type { TranslateFn } from "$components/patterns/admin/types";
  import {
    audienceSeries,
    isTariffSegment,
    lastRestoredDay,
    type AudienceSegment,
    type AudienceSnapshot,
    type AudienceView,
  } from "$lib/admin/audienceBreakdown";
  import { ChartRange, chartRangeBounds } from "$lib/admin/chartRange.svelte";
  import type { AdminStats } from "$lib/admin/statsDerivations";
  import {
    subscriptionPlanFilter,
    subscriptionPlanLabel,
    type ActiveTariff,
  } from "$lib/admin/subscriptionPlans";
  import type { UsersFilter, UsersTariffFilter } from "$lib/admin/usersRouteFilters";
  import StatsAudienceBreakdown, { type AudienceCard } from "./StatsAudienceBreakdown.svelte";
  import StatsAudienceChart from "./StatsAudienceChart.svelte";

  type Props = {
    at: TranslateFn;
    currentLang: string;
    history: AudienceSnapshot[];
    users: AdminStats["users"];
    tariffs: ActiveTariff[];
    onOpenUsers: (filter: UsersFilter, tariffFilter?: UsersTariffFilter) => void;
  };
  let { at, currentLang, history, users, tariffs, onOpenUsers }: Props = $props();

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
  const cards = $derived(view === "type" ? typeCards : tariffCards);
  // A refresh can drop the chosen tariff from the catalog; the chart then shows everyone.
  const activeCard = $derived(cards.find((card) => card.segment === picked) ?? null);
  const segment = $derived(activeCard?.segment ?? null);

  const days = $derived(audienceSeries(history, segment));
  const bounds = $derived(chartRangeBounds(days));
  const selected = $derived(range.select(days, bounds));
  const restoredDay = $derived(
    isTariffSegment(segment) ? lastRestoredDay(history, chartRangeBounds(selected)) : null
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
    // Trials are the one segment both views share.
    if (picked !== "trial") picked = null;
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
/>
<StatsAudienceBreakdown
  {at}
  {view}
  {cards}
  {currentLang}
  picked={segment}
  hint={restoredDay
    ? at("stats_audience_restored", { date: dayFormat.format(new Date(restoredDay)) })
    : at("stats_audience_breakdown_hint")}
  onPick={(next) => (picked = next)}
  onOpenAll={() => onOpenUsers("active_subscription")}
  onViewChange={changeView}
/>
