<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    AppWindow,
    CalendarDays,
    Clock,
    Cpu,
    Fingerprint,
    Pencil,
    Tag,
    Trash2,
    UserPlus,
  } from "$components/ui/icons.js";
  import { deviceClientLabel } from "$lib/webapp/deviceClient.js";
  import { deviceName, type DeviceFieldsContext } from "$lib/webapp/deviceFields";
  import { deviceFreshness } from "$lib/webapp/devicesViews";
  import type { DeviceView } from "$lib/webapp/types.js";
  import DeviceDrawing from "./DeviceDrawing.svelte";

  // The window of a device of the views that keep their rows plain (a theme's «Seats»,
  // «List», «Shelf» and «Close-up», layout.devices): all that is known of it and its actions.
  let {
    device,
    context,
    onrename,
    ondisconnect,
    ongive = null,
    onclose,
  }: {
    device: DeviceView | null;
    context: DeviceFieldsContext;
    onrename: (device: DeviceView) => void;
    ondisconnect: (device: DeviceView) => void;
    /** Gives the device to another person; null when the tariff has no place for one. */
    ongive?: ((device: DeviceView) => void) | null;
    onclose: () => void;
  } = $props();

  const { t, now } = $derived(context);
  const name = $derived(device ? deviceName(device, t) : "");
  const facts = $derived(
    device
      ? [
          {
            icon: Clock,
            label: t("wa_devices_last_connected_at"),
            value: device.last_connected_at_text || t("wa_devices_activity_unknown"),
          },
          // The name of a device that was not renamed is its model already.
          {
            icon: Tag,
            label: t("wa_devices_field_model"),
            value: device.custom_name ? String(device.default_name || "") : "",
          },
          {
            icon: AppWindow,
            label: t("wa_devices_field_client"),
            value: deviceClientLabel(device.user_agent),
          },
          {
            icon: Cpu,
            label: t("wa_devices_field_platform"),
            value: device.platform_label || "",
          },
          {
            icon: CalendarDays,
            label: t("wa_devices_field_created"),
            value: String(device.created_at_text || ""),
          },
        ].filter((fact) => fact.value)
      : []
  );
</script>

<Dialog
  open={device !== null}
  title={name}
  closeLabel={t("wa_close")}
  {onclose}
  class="payment-dialog-card webapp-device-window"
>
  {#if device}
    <div class="payment-dialog-body device-window-body">
      <div class="device-window-pic">
        <DeviceDrawing {device} state={deviceFreshness(device, now)} />
      </div>
      <dl class="device-window-facts">
        {#each facts as { icon: Icon, label, value } (label)}
          <div>
            <Icon size={16} />
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        {/each}
        {#if device.hwid_short}
          <div>
            <Fingerprint size={16} />
            <dt>HWID</dt>
            <dd><code>{device.hwid_short}</code></dd>
          </div>
        {/if}
      </dl>
      {#if device.token}
        <Button
          variant="secondary"
          class="wide"
          data-webapp-action="open-device-rename"
          onclick={() => onrename(device)}
        >
          <Pencil size={16} />
          {t("wa_devices_rename")}
        </Button>
      {/if}
      {#if device.token && ongive}
        <Button
          variant="secondary"
          class="wide"
          data-webapp-action="give-device"
          onclick={() => ongive(device)}
        >
          <UserPlus size={16} />
          {t("wa_family_give_device")}
        </Button>
      {/if}
      {#if device.can_disconnect}
        <Button
          variant="outline"
          class="wide device-disconnect-button"
          data-webapp-action="open-device-disconnect"
          onclick={() => ondisconnect(device)}
        >
          <Trash2 size={17} aria-hidden="true" />
          {t("wa_devices_disconnect")}
        </Button>
      {/if}
    </div>
  {/if}
</Dialog>

<style>
  .device-window-body {
    display: grid;
    gap: 10px;
  }
  .device-window-pic {
    height: 96px;
    margin-block: 4px 6px;
  }
  .device-window-facts {
    display: grid;
    gap: 9px;
    margin: 0 0 6px;
    font-size: 14px;
    line-height: 1.35;
  }
  .device-window-facts > div {
    display: grid;
    grid-template-columns: 16px minmax(0, auto) minmax(0, 1fr);
    align-items: start;
    gap: 2px 9px;
  }
  .device-window-facts > div > :global(svg) {
    height: 1.35em;
    color: var(--muted);
  }
  .device-window-facts dt {
    color: var(--muted);
  }
  .device-window-facts dd {
    margin: 0;
    font-weight: 600;
    text-align: end;
    overflow-wrap: anywhere;
  }
</style>
