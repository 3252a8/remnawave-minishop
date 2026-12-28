<script lang="ts">
  import { onMount } from "svelte";
  import Card from "$components/ui/card.svelte";
  import { LinearProgress } from "$components/patterns/webapp/index.js";
  import { devicesPercent } from "$lib/webapp/devicesLabels";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // The devices of an active subscription: a bar of the places taken, or the places
  // themselves. A block a theme shows only when it lists it (homeComposition.ts).
  let {
    home,
    devicesData,
    variant,
    loadDevices = () => {},
    t,
  }: {
    home: HomeView;
    devicesData: Record<string, unknown> | null | undefined;
    variant: string;
    /** Asks for the devices once: the home screen does not load them otherwise. */
    loadDevices?: () => void;
    t: Translate;
  } = $props();
  onMount(() => loadDevices());
  const subscription = $derived(home.subscription);
  const max = $derived(Number(devicesData?.max_devices ?? subscription?.max_devices ?? 0));
  const current = $derived(
    Number(
      devicesData?.current_devices ??
        (Array.isArray(devicesData?.devices) ? devicesData.devices.length : 0)
    )
  );
  /** The places drawn one by one: a limit of up to twelve. */
  const places = $derived(max > 0 && max <= 12 ? max : 0);
  const note = $derived(
    max <= 0
      ? t("wa_devices_unlimited")
      : current >= max
        ? t("wa_home_devices_full")
        : t("wa_home_devices_free", { count: max - current })
  );
</script>

{#if subscription.active && devicesData}
  <Card compact class="home-figure-card" data-part="home.devices" data-devices-view={variant}>
    <div class="home-meter-card">
      <span class="home-meter-title">{t("wa_nav_devices")}</span>
      <div class="home-meter-value">
        <strong>{current}</strong>
        {#if max > 0}<span>{t("wa_home_of_limit", { limit: String(max) })}</span>{/if}
      </div>
    </div>
    {#if variant === "slots" && places}
      <div
        class="home-slots"
        data-state={current >= max ? "reached" : undefined}
        aria-hidden="true"
      >
        {#each Array.from({ length: places }, (_, index) => index) as index (index)}
          <span class={{ "is-on": index < current }}></span>
        {/each}
      </div>
    {:else}
      <LinearProgress value={devicesPercent(devicesData)} label={t("wa_nav_devices")} />
    {/if}
    <span class="home-meter-note">{note}</span>
  </Card>
{/if}
