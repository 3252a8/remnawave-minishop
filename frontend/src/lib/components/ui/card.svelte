<script lang="ts">
  import { cn } from "$lib/utils.js";
  import type { Snippet } from "svelte";
  import type { HTMLAttributes } from "svelte/elements";

  type Props = Omit<HTMLAttributes<HTMLElement>, "class" | "children"> & {
    active?: boolean;
    compact?: boolean;
    class?: string;
    children?: Snippet;
  };

  let {
    active = false,
    compact = false,
    class: className = "",
    children,
    ...rest
  }: Props = $props();
</script>

<!-- A block that is a card passes its own `data-part`, which wins over "card";
     `data-part-base` stays "card", so `[data-part-base="card"]` reaches every card. -->
<section
  class={cn("card", active && "card-active", compact && "card-compact", className)}
  data-part="card"
  data-part-base="card"
  data-state={active ? "active" : undefined}
  {...rest}
>
  {@render children?.()}
</section>
