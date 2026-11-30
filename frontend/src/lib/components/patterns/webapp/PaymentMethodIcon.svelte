<script lang="ts">
  import type { Component } from "svelte";
  import * as Icons from "$components/ui/icons.js";
  import type { PaymentMethod } from "$lib/webapp/tariffs";
  import { paymentSettingImage } from "$lib/webapp/paymentIconImage";
  type Props = { method?: PaymentMethod; size: number; class?: string };
  let { method, size, class: className = "" }: Props = $props();
  const registry: Record<string, unknown> = Icons;
  const Icon = $derived.by(() => {
    const icon = registry[String(method?.icon || "")];
    return typeof icon === "function" ? (icon as Component<{ size: number; class: string }>) : null;
  });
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
