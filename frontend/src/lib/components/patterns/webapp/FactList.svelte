<script lang="ts">
  import type { Fact } from "./factList";

  // Facts of different kinds side by side: each with its icon and a clear gap to the next
  // one; where they do not fit in a row they stand in a column with a gap of their own
  // (styles/facts.css). Facts of one group share a list, another group is another list.
  let { items, class: className = "" }: { items: readonly Fact[]; class?: string } = $props();
</script>

{#if items.length}
  <ul class={["fact-list", className]}>
    {#each items as { icon: Icon, text, strong, label, tone, color }, index (index)}
      <li class={tone ? `is-${tone}` : ""} style:--fact-icon={tone ? undefined : color}>
        <Icon size={15} />
        <span
          >{#if label}<span class="sr-only">{label}: </span>{/if}{#if strong}<b>{strong}</b
            >{/if}{text}</span
        >
      </li>
    {/each}
  </ul>
{/if}
