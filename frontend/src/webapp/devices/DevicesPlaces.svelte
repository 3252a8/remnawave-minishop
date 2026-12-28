<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { FactList, LinearProgress, type Fact } from "$components/patterns/webapp/index.js";
  import {
    ArrowRight,
    CalendarDays,
    Clock,
    History,
    Plus,
    RefreshCw,
  } from "$components/ui/icons.js";
  import type { SummaryParams } from "$lib/theme/devicesParams";
  import {
    devicesCountLabel,
    devicesPercent,
    type DevicesProgressState,
  } from "$lib/webapp/devicesLabels";
  import { shownStatus } from "$lib/webapp/devicesStatus";
  import {
    deviceFreshness,
    idleDevice,
    latestFirst,
    SEGMENTS_LIMIT,
    seatsOf,
  } from "$lib/webapp/devicesViews";
  import type { DeviceFieldsContext } from "$lib/webapp/deviceFields";
  import { deviceAgo, deviceName } from "$lib/webapp/deviceFields";
  import { unitPluralBucket } from "$lib/webapp/plurals";
  import type { DevicesData, DeviceView, SubscriptionView, VoidAction } from "$lib/webapp/types.js";
  import PreviewExample from "../PreviewExample.svelte";
  import DeviceDrawing from "./DeviceDrawing.svelte";
  import DevicesFigure from "./DevicesFigure.svelte";
  import DevicesStatus from "./DevicesStatus.svelte";

  // The places of «Devices» as a theme draws them, each view by one thing: «Seats» — a seat
  // for every place, the devices sitting in theirs; «Large» — how many are free; «Stage» — a
  // glass figure on the card; «Line» — one low row. What to do follows the state: connect
  // while there is a place, more places once there is none, a tariff on a trial. The core's
  // own card is DevicesSummary.svelte.
  let {
    variant,
    params = {},
    devices,
    devicesData,
    subscription,
    count,
    limit,
    maxDevices,
    progressState,
    busy,
    joined = false,
    note = "",
    context,
    onopen,
    onconnect,
    onbuy,
    onchoose,
    buyExample = false,
    buyMark,
    onrefresh,
  }: {
    variant: string;
    params?: SummaryParams;
    devices: readonly DeviceView[];
    devicesData: DevicesData;
    subscription: SubscriptionView;
    count: number;
    /** The limit of devices; null without one. */
    limit: number | null;
    maxDevices: unknown;
    progressState: DevicesProgressState;
    busy: boolean;
    /** The blocks touch each other: nothing may stand out of the card. */
    joined?: boolean;
    /** What to do at the limit when no button says it; "" when there is nothing to add. */
    note?: string;
    context: DeviceFieldsContext;
    onopen: (device: DeviceView) => void;
    /** Opens the way to connect a device; null when there is no place, no way or it is in the list. */
    onconnect: VoidAction | null;
    /** Buys more places; null when there are none to buy or the button is a block of its own. */
    onbuy: VoidAction | null;
    /** Opens the tariffs, for a trial at its limit. */
    onchoose: VoidAction | null;
    /** The button for more places is an example of the theme editor's preview. */
    buyExample?: boolean;
    /** `data-preview-block` of the button for more places. */
    buyMark?: string;
    onrefresh: () => void;
  } = $props();

  const { t, language, now } = $derived(context);
  /** Before the data there are no numbers to say. */
  const known = $derived(progressState === "pending" ? null : progressState);
  const reached = $derived(known === "reached");
  const free = $derived(limit === null ? null : Math.max(0, limit - count));
  const large = $derived(variant === "number");
  const countText = $derived(devicesCountLabel(devicesData, t, maxDevices));
  // The number of «Stage» and «Line» is their view: only the others can go without it.
  const showCount = $derived(variant === "stage" || variant === "line" || params.count !== false);
  /** What the numbers of the view do not say yet. */
  const words = $derived(
    known === "available"
      ? large
        ? t("wa_devices_status_available")
        : t("wa_devices_places_free", { count: free })
      : t(known === "reached" ? "wa_devices_status_reached" : "wa_devices_status_unlimited")
  );
  const status = $derived(
    known ? shownStatus(params.status, known, { used: count, limit }, t, "", words) : null
  );
  // «Large» says itself that places are free or gone: a line without a choice repeats it.
  const showStatus = $derived(Boolean(status) && !(large && !params.status && limit !== null));
  const inHeading = $derived(status?.place === "heading" && status.form !== "none");
  const seats = $derived(seatsOf(devices.length, limit));
  const seated = $derived(latestFirst(devices).slice(0, seats.devices));
  const largeValue = $derived(String(free ?? count));
  const largeWord = $derived(
    free === null
      ? t(`wa_co_devices_word_${unitPluralBucket(count, language)}`)
      : t(`wa_devices_free_word_${unitPluralBucket(free, language)}`)
  );

  const extra = $derived.by((): Fact[] => {
    const more = Number(subscription?.extra_hwid_devices || 0);
    const date = String(subscription?.extra_hwid_devices_valid_until_text || "");
    if (more <= 0 || !date) return [];
    return [{ icon: CalendarDays, text: t("wa_devices_extra_until", { count: more, date }) }];
  });
  /** What a wide «Stage» has the room for: who was there last and who was not for long. */
  const seen = $derived.by((): Fact[] => {
    if (variant !== "stage") return [];
    const latest = latestFirst(devices)[0];
    const idle = idleDevice(devices, now);
    const fact = (device: DeviceView, icon: Fact["icon"]): Fact[] => {
      const text = deviceAgo(device, context);
      return text
        ? [
            {
              icon,
              strong: `${deviceName(device, t)}, `,
              text: t("wa_devices_seen", { ago: text }),
            },
          ]
        : [];
    };
    return [
      ...(latest ? fact(latest, Clock) : []),
      ...(idle && idle !== latest ? fact(idle, History) : []),
    ];
  });
  /** Two actions, or an action and its mark, in a narrow place: a word is enough. */
  const buyShort = $derived(
    (Boolean(onconnect) || buyExample) && (variant === "stage" || variant === "line")
  );
</script>

{#snippet refresh()}
  <Button
    variant="ghost"
    size="icon-sm"
    class="devices-places-refresh"
    onclick={onrefresh}
    disabled={busy}
    aria-label={t("wa_devices_refresh")}
    title={t("wa_devices_refresh")}
  >
    <RefreshCw size={17} />
  </Button>
{/snippet}
{#snippet statusLine()}
  {#if known && status && showStatus}<DevicesStatus {status} state={known} />{/if}
{/snippet}
{#snippet numbers()}
  <p class="devices-places-count">
    <span class="sr-only">{countText}</span>
    <strong aria-hidden="true">{count}</strong>
    <span aria-hidden="true"
      >{limit === null
        ? t(`wa_co_devices_word_${unitPluralBucket(count, language)}`)
        : t("wa_devices_of", { max: limit })}</span
    >
  </p>
{/snippet}
{#snippet notes()}
  {#if note}<p class="devices-places-note" data-status-hint="">{note}</p>{/if}
  <FactList items={extra} class="devices-places-extra" />
{/snippet}
{#snippet actions()}
  {#if onconnect || onbuy || onchoose}
    <div class="devices-places-acts">
      {#if onconnect}
        <Button
          data-webapp-action="connect-device"
          variant={count ? "secondary" : "default"}
          onclick={onconnect}
          aria-label={t("wa_devices_place_connect")}
        >
          <Plus size={17} />
          <span>{t("wa_devices_connect")}</span>
        </Button>
      {/if}
      {#if onbuy}
        <Button
          data-webapp-action="open-device-topup"
          data-preview-block={buyMark}
          variant={reached ? "default" : onconnect ? "outline" : "secondary"}
          onclick={onbuy}
          aria-label={t("wa_buy_hwid_devices")}
        >
          {#if reached && variant !== "stage"}<Plus size={17} />{/if}
          <span>{buyShort ? t("wa_devices_buy_short") : t("wa_buy_hwid_devices")}</span>
          {#if buyExample}<PreviewExample {t} />{/if}
        </Button>
      {/if}
      {#if onchoose}
        <Button data-webapp-action="open-trial-tariff-purchase" onclick={onchoose}>
          <span>{t("wa_trial_device_limit_choose_tariff")}</span>
          <ArrowRight size={17} />
        </Button>
      {/if}
    </div>
  {/if}
{/snippet}

<Card
  data-part="devices.summary"
  class={joined ? "devices-places-card is-joined" : "devices-places-card"}
  data-view={variant}
>
  <div
    class={["devices-places", { "is-few": seats.devices + seats.free < 3 }]}
    data-view={variant}
    data-state={progressState}
    data-acts={[onconnect, onbuy, onchoose].filter(Boolean).length}
  >
    {#if variant === "stage" && known}
      <DevicesFigure name={params.figure} {language} />
    {/if}
    <h1 class="sr-only">{t("wa_devices_title")}</h1>
    {#if !known}
      <div class="devices-places-pending">
        <p class="devices-places-note" role="status">{t("wa_devices_progress_pending")}</p>
        {@render refresh()}
      </div>
    {:else if large}
      <div class="devices-places-large">
        <b class="devices-places-huge" style:--digits={largeValue.length}>{largeValue}</b>
        <div class="devices-places-words">
          <div class="devices-places-title">
            <strong>{largeWord}</strong>
            {#if inHeading}{@render statusLine()}{/if}
          </div>
          {#if showCount && limit !== null}
            <p class="devices-places-taken">
              {t("wa_devices_taken", { current: count, max: limit })}
            </p>
          {/if}
          {#if !inHeading}{@render statusLine()}{/if}
        </div>
        {#if limit !== null}
          <div class="devices-places-share">
            {#if limit <= SEGMENTS_LIMIT}
              <div class="devices-segments" data-state={progressState} aria-hidden="true">
                {#each Array.from({ length: limit }, (_, index) => index) as index (index)}
                  <span class={{ "is-on": index < count }}></span>
                {/each}
              </div>
            {:else}
              <LinearProgress
                value={devicesPercent(devicesData, maxDevices)}
                label={t("wa_devices_title")}
                state={progressState}
                aria-valuetext={countText}
              />
            {/if}
          </div>
        {/if}
        {@render refresh()}
      </div>
      {@render notes()}
      {@render actions()}
    {:else}
      {#if variant === "seats"}
        <div
          class={["devices-seats", { "is-many": seats.devices + seats.free > 8 }]}
          style:--seats={seats.columns}
        >
          {#each seated as device (device.token || device.index)}
            {const ago = $derived(deviceAgo(device, context))}
            {const name = $derived(deviceName(device, t))}
            <button
              type="button"
              class="devices-seat"
              data-webapp-action="open-device"
              aria-label={ago ? `${name}, ${ago}` : name}
              title={name}
              onclick={() => onopen(device)}
            >
              <DeviceDrawing {device} state={deviceFreshness(device, now)} />
            </button>
          {/each}
          {#if seats.more}<span class="devices-seat is-more">+{seats.more}</span>{/if}
          {#each Array.from({ length: seats.free }, (_, index) => index) as index (index)}
            {#if onconnect && index === 0}
              <button
                type="button"
                class="devices-seat is-free"
                data-free-place=""
                data-webapp-action="connect-device"
                aria-label={t("wa_devices_place_connect")}
                title={t("wa_devices_place_connect")}
                onclick={onconnect}
              >
                <Plus size={20} aria-hidden="true" />
              </button>
            {:else}
              <span class="devices-seat is-free" data-free-place="" aria-hidden="true"></span>
            {/if}
          {/each}
        </div>
      {/if}
      <div class="devices-places-say">
        <div class="devices-places-words" data-place={inHeading ? "heading" : undefined}>
          {#if showCount}{@render numbers()}{/if}
          {@render statusLine()}
        </div>
        {@render refresh()}
      </div>
      {@render notes()}
      {@render actions()}
      {#if seen.length}<FactList items={seen} class="devices-places-seen" />{/if}
    {/if}
  </div>
</Card>
