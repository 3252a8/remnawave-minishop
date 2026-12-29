<script lang="ts">
  import { iconByName } from "$components/ui/iconSet";
  import type { PaymentMethod } from "$lib/webapp/tariffs";
  import { paymentSettingImage } from "$lib/webapp/paymentIconImage";
  type Props = { method?: PaymentMethod; size: number; class?: string };
  let { method, size, class: className = "" }: Props = $props();
  const Icon = $derived(iconByName(method?.icon));
  const src = $derived(paymentSettingImage(method?.icon_url));
  let broken = $state("");
</script>

{#if src && src !== broken}<img
    class={className}
    {src}
    width={size}
    height={size}
    alt=""
    onerror={() => (broken = src)}
  />{:else if Icon}<Icon {size} class={className} />{/if}

<style>
  img {
    flex: none;
    object-fit: contain;
  }
</style>
