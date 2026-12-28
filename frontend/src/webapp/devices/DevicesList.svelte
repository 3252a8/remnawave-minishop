<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import { ChevronRight, Pencil, Trash2 } from "$components/ui/icons.js";
  import { DEVICE_ACTIONS, type ListParams } from "$lib/theme/devicesParams";
  import { deviceFacts, deviceName, type DeviceFieldsContext } from "$lib/webapp/deviceFields";
  import { deviceFreshness, latestFirst } from "$lib/webapp/devicesViews";
  import type { DeviceView } from "$lib/webapp/types.js";
  import DeviceDrawing from "./DeviceDrawing.svelte";
  import { deviceFactItems } from "./deviceFactItems";

  // «List»: a row for every device, the latest there first — what it is, its name, when it
  // was there and what the theme shows of it. The row opens the device's window; a wide one
  // has the actions beside. With no place left the device unused for the longest offers to
  // be disconnected.
  let {
    devices,
    params = {},
    context,
    idle,
    onopen,
    onrename,
    ondisconnect,
  }: {
    devices: readonly DeviceView[];
    params?: ListParams;
    context: DeviceFieldsContext;
    /** The device to take off a full list; null when there is none. */
    idle: DeviceView | null;
    onopen: (device: DeviceView) => void;
    onrename: (device: DeviceView) => void;
    ondisconnect: (device: DeviceView) => void;
  } = $props();

  const { t, now } = $derived(context);
  const actions = $derived<readonly string[]>(params.actions ?? DEVICE_ACTIONS);
  const sorted = $derived(latestFirst(devices));
</script>

<Card class="devices-rows-card">
  <div class={["devices-rows", { "is-iconless": params.icon === false }]}>
    {#each sorted as device (device.token || device.index)}
      {const name = $derived(deviceName(device, t))}
      {const facts = $derived(deviceFacts(device, params.fields, "list", context))}
      {const time = $derived(facts.find((fact) => fact.field === "last_active"))}
      {const offered = $derived(device === idle && actions.includes("disconnect"))}
      {const rename = $derived(Boolean(device.token) && actions.includes("rename"))}
      {const disconnect = $derived(
        Boolean(device.can_disconnect) && actions.includes("disconnect")
      )}
      <div class="devices-row" data-part="list.row" data-idle={device === idle ? "" : undefined}>
        {#if params.icon !== false}
          <span class="devices-row-pic">
            <DeviceDrawing {device} state={deviceFreshness(device, now)} />
          </span>
        {/if}
        <button
          type="button"
          class="devices-row-name devices-open"
          data-webapp-action="open-device"
          onclick={() => onopen(device)}
        >
          {name}
        </button>
        <span class="devices-row-time">
          {#if time}<span><span class="sr-only">{time.label}: </span>{time.text}</span>{/if}
          <ChevronRight size={16} aria-hidden="true" />
        </span>
        <FactList
          class="devices-facts"
          items={deviceFactItems(facts.filter((fact) => fact !== time))}
        />
        {#if rename || disconnect}
          <span class="devices-row-tools">
            {#if rename}
              <Button
                variant="ghost"
                size="icon-sm"
                data-webapp-action="open-device-rename"
                onclick={() => onrename(device)}
                aria-label={t("wa_devices_rename_named", { device: name })}
                title={t("wa_devices_rename")}
              >
                <Pencil size={16} />
              </Button>
            {/if}
            {#if disconnect && !offered}
              <Button
                variant="ghost"
                size="icon-sm"
                class="devices-off"
                data-webapp-action="open-device-disconnect"
                onclick={() => ondisconnect(device)}
                aria-label={t("wa_devices_disconnect_named", { device: name })}
                title={t("wa_devices_disconnect")}
              >
                <Trash2 size={16} />
              </Button>
            {/if}
          </span>
        {/if}
        {#if offered}
          <div class="devices-row-idle">
            <span>{t("wa_devices_idle")}</span>
            <Button
              variant="outline"
              class="devices-off"
              data-webapp-action="open-device-disconnect"
              onclick={() => ondisconnect(device)}
              aria-label={t("wa_devices_disconnect_named", { device: name })}
            >
              <Trash2 size={16} />
              {t("wa_devices_disconnect_confirm")}
            </Button>
          </div>
        {/if}
      </div>
    {/each}
  </div>
</Card>
