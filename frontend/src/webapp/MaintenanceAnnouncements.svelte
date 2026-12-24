<script lang="ts">
  import type { ServerStatusData } from "$lib/webapp/stores/serverStatusStore.svelte";
  import { parseMaintenanceAppearance } from "$lib/webapp/bannerAppearance";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import type { Translate } from "$lib/webapp/types";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  import HomeBannerClose from "./HomeBannerClose.svelte";
  type Props = {
    status: ServerStatusData | null;
    language: string;
    dismissals: HomeBannerDismissals;
    t: Translate;
  };
  let { status, language, dismissals, t }: Props = $props();
  const appearance = $derived(parseMaintenanceAppearance(status?.maintenance_appearance));
  let now = $state(Date.now());
  const active = $derived(
    status?.enabled && !status.stale
      ? (status.maintenance || []).filter(
          (window) => !window.endsAt || Date.parse(window.endsAt) > now
        )
      : []
  );
  $effect(() => {
    const ends = active
      .flatMap((item) => (item.endsAt ? [Date.parse(item.endsAt)] : []))
      .filter(Number.isFinite);
    if (!ends.length) return;
    const timer = setTimeout(
      () => {
        now = Date.now();
      },
      Math.max(0, Math.min(2_147_000_000, Math.min(...ends) - Date.now() + 1))
    );
    return () => clearTimeout(timer);
  });
  // "Nov 30, 11:21 – 11:51 AM GMT+3": the shared date is printed once and the zone
  // reads as a short name, so the line no longer breaks before a raw IANA id.
  function period(item: NonNullable<ServerStatusData["maintenance"]>[number], lang: string) {
    const format = new Intl.DateTimeFormat(lang, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: item.timezone || "UTC",
      timeZoneName: "short",
    });
    const start = item.startsAt ? new Date(item.startsAt) : null;
    const end = item.endsAt ? new Date(item.endsAt) : null;
    if (start && end) return format.formatRange(start, end);
    const single = start ?? end;
    return single ? format.format(single) : "";
  }
</script>

{#each active as item (item.id)}
  {const dismissible = $derived(appearance.tone !== "danger")}
  {const bannerKey = $derived(`maintenance:${encodeURIComponent(item.id)}`)}
  {#if !dismissible || dismissals.isVisible(bannerKey)}
    {#snippet dismissAction()}
      <HomeBannerClose {dismissals} {bannerKey} {t} />
    {/snippet}
    <HomeAnnouncement
      alignWithSubscription
      title={item.title}
      body={item.content}
      period={period(item, language)}
      {...appearance}
      action={dismissible ? dismissAction : undefined}
    />
  {/if}
{/each}
