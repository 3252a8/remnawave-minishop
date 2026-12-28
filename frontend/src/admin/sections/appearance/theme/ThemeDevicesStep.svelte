<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    devicesParamsOf,
    devicesVariantOf,
    withDevicesParam,
  } from "$lib/admin/themeDevicesEditor";
  import type { CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { DevicesListView } from "$lib/webapp/deviceFields";
  import type { Translate } from "$lib/webapp/types";
  import ThemeDevicesList from "./ThemeDevicesList.svelte";
  import ThemeDevicesSummary from "./ThemeDevicesSummary.svelte";
  import ThemeScreenComposer from "./ThemeScreenComposer.svelte";

  // «Devices»: the places with their status, the button for more and the devices — cards, a
  // list, a shelf or a close-up — with what a device shows.
  let {
    at,
    builder,
    plugins = [],
    pictures,
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    plugins?: readonly CabinetPluginBlock[];
    pictures: CheckoutPictures;
    onchange: (next: ThemeBuilder) => void;
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();
</script>

<ThemeScreenComposer {at} {builder} screen="devices" {plugins} {pictures} {onchange} {ondevice}>
  {#snippet panel(type, list)}
    {#if type === "summary"}
      <ThemeDevicesSummary
        {at}
        params={devicesParamsOf(builder, list, "summary")}
        view={devicesVariantOf(builder, list, "summary") ?? "bar"}
        {pictures}
        onchange={(path, value) =>
          onchange(withDevicesParam(builder, list, "summary", path, value))}
      />
    {:else if type === "list"}
      <ThemeDevicesList
        {at}
        params={devicesParamsOf(builder, list, "list")}
        view={(devicesVariantOf(builder, list, "list") ?? "cards") as DevicesListView}
        onchange={(path, value) => onchange(withDevicesParam(builder, list, "list", path, value))}
      />
    {/if}
  {/snippet}
</ThemeScreenComposer>
