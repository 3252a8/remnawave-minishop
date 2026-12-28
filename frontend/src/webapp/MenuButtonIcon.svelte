<script lang="ts">
  import type { Component } from "svelte";
  import * as Icons from "$components/ui/icons.js";

  type IconComponent = Component<{ size?: number | string }>;
  const iconRegistry: Record<string, unknown> = Icons;

  let {
    icon = "",
    fallback = "",
    size = 21,
  }: {
    icon?: string;
    /** Drawn for a name this version does not know. */
    fallback?: string;
    size?: number;
  } = $props();
  const Icon = $derived(
    [icon, fallback]
      .map((name) => iconRegistry[name])
      .find((item): item is IconComponent => typeof item === "function")
  );
</script>

{#if Icon}<Icon {size} />{/if}
