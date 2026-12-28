<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import { Ellipsis, Pencil, Plus, Trash2 } from "$components/ui/icons.js";
  import type { ListParams } from "$lib/theme/devicesParams";
  import {
    deviceAgo,
    deviceFacts,
    deviceName,
    type DeviceFieldsContext,
  } from "$lib/webapp/deviceFields";
  import { deviceFreshness, latestFirst } from "$lib/webapp/devicesViews";
  import type { DeviceView, VoidAction } from "$lib/webapp/types.js";
  import { fitWords } from "../home/fitWords.js";
  import DeviceDrawing from "./DeviceDrawing.svelte";
  import { deviceFactItems } from "./deviceFactItems";

  // «Close-up»: one device large with its actions, the others beside to choose from, the
  // latest there first. It opens on the latest one; with no place left, on the device
  // unused for the longest, the one to take off.
  let {
    devices,
    params = {},
    context,
    idle,
    onopen,
    onrename,
    ondisconnect,
    onconnect,
  }: {
    devices: readonly DeviceView[];
    params?: ListParams;
    context: DeviceFieldsContext;
    /** The device to take off a full list; null when there is none. */
    idle: DeviceView | null;
    onopen: (device: DeviceView) => void;
    onrename: (device: DeviceView) => void;
    ondisconnect: (device: DeviceView) => void;
    /** Connects a device to a free place; null when there is none or no way to. */
    onconnect: VoidAction | null;
  } = $props();

  const { t, now } = $derived(context);
  const keyOf = (device: DeviceView) => String(device.token || device.index);
  const sorted = $derived(latestFirst(devices));
  let picked = $state("");
  const shown = $derived(
    sorted.find((device) => keyOf(device) === picked) ?? idle ?? sorted[0] ?? null
  );
</script>

{#if shown}
  {const name = $derived(deviceName(shown, t))}
  {const items = $derived(
    deviceFactItems(deviceFacts(shown, params.fields, "focus", context), shown === idle)
  )}
  <Card class="devices-focus-card">
    <div
      class={["devices-focus", { "is-alone": sorted.length + (onconnect ? 1 : 0) < 2 }]}
      {@attach fitWords}
    >
      <div class="devices-focus-main" aria-live="polite">
        <span class="devices-focus-pic">
          <DeviceDrawing device={shown} state={deviceFreshness(shown, now)} />
        </span>
        <div class="devices-focus-text">
          <h2>{name}</h2>
          {#if shown === idle}<p class="devices-focus-idle">{t("wa_devices_idle")}</p>{/if}
          <FactList {items} class="devices-facts" />
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          class="devices-focus-more"
          data-webapp-action="open-device"
          onclick={() => onopen(shown)}
          aria-label={t("wa_devices_open_actions", { device: name })}
          title={t("wa_devices_open_actions", { device: name })}
        >
          <Ellipsis size={17} />
        </Button>
        {#if shown.token || shown.can_disconnect}
          <div class="devices-places-acts">
            {#if shown.token}
              <Button
                variant="secondary"
                data-webapp-action="open-device-rename"
                onclick={() => onrename(shown)}
              >
                <Pencil size={16} />
                <span>{t("wa_devices_rename")}</span>
              </Button>
            {/if}
            {#if shown.can_disconnect}
              <Button
                variant="secondary"
                class="devices-off"
                data-webapp-action="open-device-disconnect"
                onclick={() => ondisconnect(shown)}
              >
                <Trash2 size={16} />
                <span>{t("wa_devices_disconnect_confirm")}</span>
              </Button>
            {/if}
          </div>
        {/if}
      </div>
      {#if sorted.length + (onconnect ? 1 : 0) > 1}
        <div
          class={["devices-reel", { "is-many": sorted.length > 7 }]}
          role="group"
          aria-label={t("wa_devices_title")}
        >
          {#each sorted as device (keyOf(device))}
            {const ago = $derived(deviceAgo(device, context) || device.platform_label || "")}
            <button
              type="button"
              class="devices-reel-item"
              aria-pressed={device === shown}
              aria-label={ago ? `${deviceName(device, t)}, ${ago}` : deviceName(device, t)}
              title={deviceName(device, t)}
              onclick={() => (picked = keyOf(device))}
            >
              <span class="devices-reel-pic">
                <DeviceDrawing {device} state={deviceFreshness(device, now)} />
              </span>
              <span class="devices-reel-text" aria-hidden="true">
                <strong>{deviceName(device, t)}</strong>
                {#if ago}<small>{ago}</small>{/if}
              </span>
            </button>
          {/each}
          {#if onconnect}
            <button
              type="button"
              class="devices-reel-item is-free"
              data-free-place=""
              data-webapp-action="connect-device"
              aria-label={t("wa_devices_place_connect")}
              title={t("wa_devices_place_connect")}
              onclick={onconnect}
            >
              <span class="devices-reel-pic"><Plus size={20} aria-hidden="true" /></span>
              <span class="devices-reel-text" aria-hidden="true"
                ><strong>{t("wa_devices_connect")}</strong></span
              >
            </button>
          {/if}
        </div>
      {/if}
    </div>
  </Card>
{/if}
