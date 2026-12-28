<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { Plus } from "$components/ui/icons.js";
  import type { Translate, VoidAction } from "$lib/webapp/types.js";
  import DeviceDrawing from "./DeviceDrawing.svelte";

  // The list of a theme before the first device: what will stand here, and the way to
  // connect one where the places over it have no button for that.
  let { t, onconnect }: { t: Translate; onconnect: VoidAction | null } = $props();
</script>

<Card class="devices-none">
  <span class="devices-none-row">
    {#each ["phone", "laptop", "tv", "router"] as shape (shape)}
      <DeviceDrawing device={shape} state="ghost" />
    {/each}
  </span>
  <strong>{t("wa_devices_empty")}</strong>
  <span>{t("wa_devices_empty_about")}</span>
  {#if onconnect}
    <Button data-webapp-action="connect-device" onclick={onconnect}>
      <Plus size={17} />
      <span>{t("wa_devices_place_connect")}</span>
    </Button>
  {/if}
</Card>
