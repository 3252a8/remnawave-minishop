<script lang="ts">
  import { slide } from "svelte/transition";
  import Card from "$components/ui/card.svelte";
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { LinearProgress } from "$components/patterns/webapp/index.js";
  import type { VoidAction } from "$lib/webapp/types.js";

  // A card of a meter in a theme's arrangement: the figure large, what it is a part of, the
  // theme's bar, and the line that says when it starts anew. A tap adds traffic where the
  // shop sells it; the servers of the premium traffic open under the question mark.
  let {
    part,
    class: className = "",
    title,
    value,
    of,
    percent,
    note,
    details = [],
    onclick,
    action,
    actionLabel,
  }: {
    part: string;
    class?: string;
    title: string;
    value: string;
    of: string;
    percent: number;
    note: string;
    /** Names behind the question mark. */
    details?: readonly string[];
    onclick?: VoidAction;
    action: string;
    actionLabel: string;
  } = $props();
  const id = $props.id();
  let open = $state(false);
</script>

<Card compact class={`home-figure-card ${className}`} data-part={part} data-traffic-view="bar">
  {#if onclick}
    <button
      data-webapp-action={action}
      class="card-click-target"
      type="button"
      {onclick}
      aria-label={actionLabel}
    ></button>
  {/if}
  <div class="home-meter-card">
    <span class="home-meter-title">
      {title}
      {#if details.length}
        <button
          class="home-meter-more"
          type="button"
          aria-expanded={open}
          aria-controls={id}
          aria-label={title}
          onclick={() => (open = !open)}
        >
          <CircleQuestionMark size={15} />
        </button>
      {/if}
    </span>
    <div class="home-meter-value"><strong>{value}</strong> <span>{of}</span></div>
  </div>
  <LinearProgress value={percent} label={title} />
  {#if note}<span class="home-meter-note">{note}</span>{/if}
  {#if open}
    <div {id} class="home-meter-details" transition:slide={{ duration: 220 }}>
      {#each details as name (name)}<span>{name}</span>{/each}
    </div>
  {/if}
</Card>
