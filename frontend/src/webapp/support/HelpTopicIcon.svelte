<script lang="ts">
  import type { Component } from "svelte";
  import * as Icons from "$components/ui/icons.js";

  // The owner picks the icon from the same set in the admin panel. A name this version
  // does not have still marks a topic, so the tiles keep their shape.
  let { icon, size = 20 }: { icon: string; size?: number } = $props();
  const Icon = $derived(
    ((Icons as Record<string, unknown>)[icon] ?? Icons.CircleQuestionMark) as Component<{
      size?: number;
      "aria-hidden"?: "true";
    }>
  );
</script>

<Icon {size} aria-hidden="true" />
