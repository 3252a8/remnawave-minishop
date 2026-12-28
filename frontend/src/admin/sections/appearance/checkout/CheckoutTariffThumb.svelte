<script lang="ts">
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import BuilderPictureThumb from "../../../builder/BuilderPictureThumb.svelte";

  // A tariff as the customer meets it: its picture, or the first letter of its name.
  let { look }: { look: TariffLook } = $props();
</script>

<span class="cb-tariff-thumb" style:--cb-thumb-accent={look.accent || null}>
  {#if look.picture}<BuilderPictureThumb picture={look.picture} />{:else}<b aria-hidden="true"
      >{[...look.name][0]}</b
    >{/if}
</span>

<style>
  .cb-tariff-thumb {
    --cb-thumb-accent: var(--admin-border-strong);
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    overflow: hidden;
    border: 1px solid color-mix(in srgb, var(--cb-thumb-accent) 55%, transparent);
    border-radius: 11px;
    background: color-mix(in srgb, var(--cb-thumb-accent) 18%, var(--admin-surface));
  }
  b {
    color: var(--admin-muted);
    font-size: 16px;
    font-weight: 600;
  }
</style>
