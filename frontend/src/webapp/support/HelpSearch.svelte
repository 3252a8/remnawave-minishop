<script lang="ts">
  import Input from "$components/ui/input.svelte";
  import { Search, X } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";

  let { query = $bindable(""), t }: { query?: string; t: Translate } = $props();
  let root = $state<HTMLElement | null>(null);

  function clear() {
    query = "";
    root?.querySelector("input")?.focus();
  }
</script>

<div class="help-search" role="search" bind:this={root}>
  <Search size={18} aria-hidden="true" />
  <Input
    bind:value={query}
    maxlength={120}
    autocomplete="off"
    enterkeyhint="search"
    aria-label={t("wa_help_search")}
    placeholder={t("wa_help_search_placeholder")}
    onkeydown={(event) => {
      if (event.key === "Escape" && query) {
        event.stopPropagation();
        clear();
      }
    }}
  />
  {#if query}
    <button type="button" aria-label={t("wa_help_search_clear")} onclick={clear}>
      <X size={17} aria-hidden="true" />
    </button>
  {/if}
</div>

<style>
  .help-search {
    position: relative;
    display: flex;
    align-items: center;
  }
  .help-search > :global(svg) {
    position: absolute;
    left: 14px;
    z-index: 1;
    color: var(--muted);
    pointer-events: none;
  }
  /* Room for the icons outranks the padding a theme gives to every input. */
  .help-search > :global(.input.input.input) {
    padding-inline: 42px 44px;
  }
  button {
    position: absolute;
    right: 1px;
    display: grid;
    width: 44px;
    height: 44px;
    place-items: center;
    padding: 0;
    border: 0;
    border-radius: var(--radius-inner);
    background: transparent;
    color: var(--muted);
    cursor: pointer;
  }
  button:hover {
    color: var(--text);
  }
  button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -4px;
  }
</style>
