<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import { Plus } from "$components/ui/icons.js";
  import type { ListParams } from "$lib/theme/devicesParams";
  import { deviceFacts, deviceName, type DeviceFieldsContext } from "$lib/webapp/deviceFields";
  import {
    deviceFreshness,
    latestFirst,
    shelfAlone,
    shelfGridStyle,
    shelfPlaces,
  } from "$lib/webapp/devicesViews";
  import type { DeviceView, VoidAction } from "$lib/webapp/types.js";
  import { fitWords } from "../home/fitWords.js";
  import DeviceDrawing from "./DeviceDrawing.svelte";
  import { deviceFactItems } from "./deviceFactItems";

  // «Shelf»: every device drawn large on its board, the latest there first, and the free
  // places as the theme shows them — a way to connect a device where there is one. Many
  // devices stand in low tiles. The last tile takes what is left of its row; alone in it, it
  // lies on its side.
  let {
    devices,
    limit,
    params = {},
    context,
    onopen,
    onconnect,
  }: {
    devices: readonly DeviceView[];
    /** The limit of devices; null without one. */
    limit: number | null;
    params?: ListParams;
    context: DeviceFieldsContext;
    onopen: (device: DeviceView) => void;
    /** Opens the guide or the link to connect; null when the customer has neither. */
    onconnect: VoidAction | null;
  } = $props();

  /** More tiles than this stand low. */
  const TALL_LIMIT = 8;
  const { t, now } = $derived(context);
  const places = $derived(shelfPlaces(limit, devices.length, params.free, Boolean(onconnect)));
  const freeTiles = $derived(
    places.kind === "none" ? 0 : places.kind === "each" ? places.count : 1
  );
  const tiles = $derived(devices.length + freeTiles);
  const sorted = $derived(latestFirst(devices));
  const freeText = $derived(
    places.kind === "one"
      ? places.count === null
        ? t("wa_devices_status_unlimited")
        : t("wa_devices_places_free", { count: places.count })
      : t("wa_devices_place_free")
  );
</script>

<div class={["devices-shelf-box", { "is-many": tiles > TALL_LIMIT }]} {@attach fitWords}>
  <div class="devices-shelf" style={shelfGridStyle(tiles)} data-alone={shelfAlone(tiles)}>
    {#each sorted as device (device.token || device.index)}
      {const items = $derived(
        deviceFactItems(deviceFacts(device, params.fields, "shelf", context))
      )}
      <Card class="devices-tile" data-state-fresh={deviceFreshness(device, now)}>
        {#if params.icon !== false}
          <span class="devices-tile-board">
            <DeviceDrawing {device} state={deviceFreshness(device, now)} />
          </span>
        {/if}
        <span class="devices-tile-text">
          <button
            type="button"
            class="devices-open"
            data-webapp-action="open-device"
            onclick={() => onopen(device)}>{deviceName(device, t)}</button
          >
          <FactList {items} class="devices-facts" />
        </span>
      </Card>
    {/each}
    {#each Array.from({ length: freeTiles }, (_, index) => index) as index (index)}
      <div class="devices-tile is-free" data-free-place="">
        {#if params.icon !== false}
          <span class="devices-tile-board">
            <span class="devices-tile-plus"
              >{#if onconnect}<Plus size={20} aria-hidden="true" />{/if}</span
            >
            <DeviceDrawing device="phone" state="ghost" />
          </span>
        {/if}
        <span class="devices-tile-text">
          {#if onconnect}
            <button
              type="button"
              class="devices-open"
              data-webapp-action="connect-device"
              onclick={onconnect}>{t("wa_devices_connect")}</button
            >
            <span class="devices-tile-note">{freeText}</span>
          {:else}
            <strong>{freeText}</strong>
          {/if}
        </span>
      </div>
    {/each}
  </div>
</div>
