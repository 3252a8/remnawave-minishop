<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { DeviceGlyph } from "$components/patterns/webapp/index.js";
  import { Ellipsis, Pencil, Trash2, UserPlus } from "$components/ui/icons.js";
  import { DEVICE_ACTIONS, type ListParams } from "$lib/theme/devicesParams";
  import { deviceCardFields, type DeviceFieldsContext } from "$lib/webapp/deviceFields";
  import type { DeviceView, Translate } from "$lib/webapp/types.js";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";

  // «Cards»: the core's own list of devices. A theme says what a card shows, in
  // order, and which actions stand on it; an action it takes off the card is in the
  // device's window, which the card then opens.
  let {
    devices,
    params = {},
    context,
    onopen,
    onrename,
    ondisconnect,
    ongive = null,
    t,
  }: {
    devices: readonly DeviceView[];
    params?: ListParams;
    context: DeviceFieldsContext;
    onopen: (device: DeviceView) => void;
    onrename: (device: DeviceView) => void;
    ondisconnect: (device: DeviceView) => void;
    /** Gives the device to another person; null when the tariff has no place for one. */
    ongive?: ((device: DeviceView) => void) | null;
    t: Translate;
  } = $props();

  const actions = $derived<readonly string[]>(params.actions ?? DEVICE_ACTIONS);
  const icon = $derived(params.icon !== false);
  /** An action the device has that is not on its card. */
  const needsWindow = (device: DeviceView) =>
    Boolean(
      (device.token && !actions.includes("rename")) ||
      (device.can_disconnect && !actions.includes("disconnect"))
    );
</script>

<div class="devices-list">
  {#each devices as device (device.token || device.index)}
    {const deviceContext = $derived({ device: Object.freeze({ ...device }) })}
    {const fields = $derived(deviceCardFields(device, params.fields, context))}
    {const name = $derived(
      device.display_name || t("wa_device_fallback_name", { index: device.index })
    )}
    <UserExtensionPoint target="user.devices.card" context={deviceContext}>
      <Card data-part="devices.card" class="device-card">
        <UserExtensionPoint target="user.devices.card.header" context={deviceContext}>
          <div class={["device-card-head", { "is-iconless": !icon }]}>
            {#if icon}
              <div class="device-icon"><DeviceGlyph {device} size={24} /></div>
            {/if}
            <span class="device-name-row">
              <strong>{name}</strong>
              {#if device.token && actions.includes("rename")}
                <Button
                  variant="ghost"
                  size="icon-sm"
                  data-webapp-action="open-device-rename"
                  onclick={() => onrename(device)}
                  aria-label={t("wa_devices_rename")}
                  title={t("wa_devices_rename")}
                >
                  <Pencil size={15} />
                </Button>
              {/if}
              {#if device.token && ongive}
                <Button
                  variant="ghost"
                  size="icon-sm"
                  data-webapp-action="give-device"
                  onclick={() => ongive(device)}
                  aria-label={t("wa_family_give_device_named", { device: name })}
                  title={t("wa_family_give_device")}
                >
                  <UserPlus size={15} />
                </Button>
              {/if}
              {#if fields.line}<small>{fields.line}</small>{/if}
            </span>
            {#if needsWindow(device)}
              <span class="device-card-open"
                ><Button
                  variant="ghost"
                  size="icon-sm"
                  data-webapp-action="open-device"
                  onclick={() => onopen(device)}
                  aria-label={t("wa_devices_open_actions", { device: name })}
                  title={t("wa_devices_open_actions", { device: name })}
                >
                  <Ellipsis size={17} />
                </Button></span
              >
            {/if}
          </div>
        </UserExtensionPoint>
        <UserExtensionPoint target="user.devices.card.details" context={deviceContext}>
          <!-- The core keeps the place of the details; a theme's choice of none takes no room. -->
          {#if fields.rows.length || !params.fields}
            <div class={["device-meta", { "is-iconless": !icon }]}>
              {#each fields.rows as row (row.field)}
                <div>
                  <span>{row.label}</span>
                  {#if row.field === "hwid"}<code>{row.value}</code>
                  {:else}<strong>{row.value}</strong>{/if}
                </div>
              {/each}
            </div>
          {/if}
        </UserExtensionPoint>
        <UserExtensionPoint target="user.devices.card.actions" context={deviceContext}>
          {#if device.can_disconnect && actions.includes("disconnect")}
            <Button
              data-webapp-action="open-device-disconnect"
              variant="outline"
              class="wide device-disconnect-button"
              title={t("wa_devices_disconnect")}
              onclick={() => ondisconnect(device)}
            >
              <Trash2 size={17} aria-hidden="true" />
              <span class="device-disconnect-label">{t("wa_devices_disconnect")}</span>
            </Button>
          {/if}
        </UserExtensionPoint>
      </Card>
    </UserExtensionPoint>
  {/each}
</div>

<style>
  /* Renaming and giving stand side by side; a card with one action keeps its place. */
  .device-name-row:has(> :global(.btn + .btn)) {
    grid-template-columns: minmax(0, 1fr) auto auto;
  }
  .device-name-row > :global(.btn + .btn) {
    grid-column: 3;
  }
  .device-card-head:has(> .device-card-open) {
    grid-template-columns: 38px minmax(0, 1fr) auto;
  }
  .device-card-head.is-iconless {
    grid-template-columns: minmax(0, 1fr);
  }
  .device-card-head.is-iconless:has(> .device-card-open) {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  @media (min-width: 1024px) {
    .device-card-head:not(.is-iconless):has(> .device-card-open) {
      grid-template-columns: 46px minmax(0, 1fr) auto;
    }
  }
</style>
