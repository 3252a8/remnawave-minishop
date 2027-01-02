<script lang="ts">
  import type { Component, Snippet } from "svelte";
  import Skeleton from "$components/ui/skeleton.svelte";

  export type ArrivalFact = {
    icon: Component<{ size?: number; "aria-hidden"?: "true" }>;
    text: string;
    strong?: string;
  };

  // What a person came for, the same for every link: a picture, one line, and the facts to
  // decide by. A guest sees it over the sign-in form, a customer before the cabinet.
  let {
    title,
    lead = "",
    facts = [],
    loading = false,
    picture,
  }: {
    title: string;
    lead?: string;
    facts?: readonly ArrivalFact[];
    /** The answer is on its way: the page keeps the place of what it will say. */
    loading?: boolean;
    picture: Snippet;
  } = $props();
</script>

<section class="arrival-intro" aria-labelledby="arrival-title" aria-busy={loading}>
  {@render picture()}
  <div class="arrival-words">
    <h1 id="arrival-title">{title}</h1>
    {#if lead}<p>{lead}</p>{/if}
  </div>
  {#if loading}
    <ul aria-hidden="true">
      {#each [0, 1, 2] as row (row)}<li><Skeleton variant={row ? "short" : "line"} /></li>{/each}
    </ul>
  {:else if facts.length}
    <ul>
      {#each facts as { icon: Icon, text, strong }, index (index)}
        <li>
          <Icon size={19} aria-hidden="true" />
          <span
            >{#if strong}<b>{strong}</b>{/if}
            {text}</span
          >
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .arrival-intro {
    display: grid;
    justify-items: center;
    min-width: 0;
    gap: 16px;
  }
  .arrival-words {
    display: grid;
    min-width: 0;
    gap: 8px;
    text-align: center;
  }
  h1,
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  h1 {
    font-size: 24px;
    font-weight: 700;
    line-height: 1.25;
    text-wrap: balance;
  }
  p {
    color: var(--muted);
    font-size: 15px;
    line-height: 1.5;
    text-wrap: pretty;
  }
  ul {
    display: grid;
    width: 100%;
    max-width: 320px;
    margin: 0;
    padding: 0;
    gap: 10px;
    list-style: none;
  }
  li {
    display: flex;
    align-items: flex-start;
    min-height: 21px;
    gap: 12px;
    font-size: 15px;
    line-height: 1.4;
  }
  li > span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  b {
    font-weight: 700;
  }
  ul :global(svg) {
    flex: none;
    margin-top: 1px;
    color: var(--accent);
  }
</style>
