<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import { Search, X } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { searchSettingsEntries, type SettingsSearchEntry } from "$lib/admin/settingsSearch";
  import type { Translate } from "$lib/webapp/types";

  let {
    at,
    entries,
    current = "",
    onchoose,
  }: {
    at: Translate;
    entries: SettingsSearchEntry[];
    current?: string;
    onchoose: (entry: SettingsSearchEntry) => void;
  } = $props();

  let query = $state("");
  let open = $state(false);
  let list = $state<HTMLElement | null>(null);
  let box = $state<HTMLElement | null>(null);
  const input = () => box?.querySelector<HTMLElement>("input") ?? null;
  const asked = $derived(query.trim().length > 0);
  const visible = $derived(open && asked);
  const results = $derived(searchSettingsEntries(entries, query, 12));

  function choose(entry: SettingsSearchEntry): void {
    open = false;
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    onchoose(entry);
  }
  function keydown(event: KeyboardEvent): void {
    if (event.key === "Escape") open = false;
    else if (event.key === "Enter" && results[0]) {
      event.preventDefault();
      choose(results[0]);
    } else if (event.key === "ArrowDown" && visible) {
      event.preventDefault();
      list?.querySelector<HTMLElement>("[role=option]")?.focus();
    }
  }
  function moveInList(event: KeyboardEvent): void {
    if (event.key === "Escape") {
      open = false;
      input()?.focus();
      return;
    }
    const step = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    if (!step || !list) return;
    event.preventDefault();
    const options = [...list.querySelectorAll<HTMLElement>("[role=option]")];
    const next = options.indexOf(document.activeElement as HTMLElement) + step;
    (options[next] ?? (next < 0 ? input() : null))?.focus();
  }
  function focusOut(event: FocusEvent): void {
    if (!box?.contains(event.relatedTarget as Node | null)) open = false;
  }
  function keepFocus(event: PointerEvent): void {
    // Let a touch scroll the results without following the first option under the finger.
    if (event.button === 0) event.preventDefault();
  }
</script>

<div class="admin-settings-search" onfocusout={focusOut} bind:this={box}>
  <div class="admin-settings-search-box">
    <Search class="admin-settings-search-icon" size={16} aria-hidden="true" />
    <Input
      class="admin-settings-search-input"
      type="search"
      bind:value={query}
      autocomplete="off"
      placeholder={at("settings_search_placeholder")}
      aria-label={at("settings_search_aria", {}, "Search settings")}
      aria-controls="admin-settings-search-results"
      aria-expanded={visible}
      onfocus={() => (open = asked)}
      oninput={() => (open = true)}
      onkeydown={keydown}
    />
    {#if asked}
      <AdminButton
        class="admin-settings-search-clear"
        size="sm"
        variant="ghost"
        title={at("clear", {}, "Clear")}
        aria-label={at("clear", {}, "Clear")}
        onclick={() => {
          query = "";
          open = false;
        }}><X size={13} /></AdminButton
      >
    {/if}
  </div>
  {#if visible}
    <div
      id="admin-settings-search-results"
      class="admin-settings-search-results"
      role="listbox"
      tabindex="-1"
      aria-label={at("settings_search_results", {}, "Settings search results")}
      bind:this={list}
      onkeydown={moveInList}
    >
      {#each results as result (result.key)}
        <button
          type="button"
          class={["admin-settings-search-result", { "is-active": current === result.key }]}
          role="option"
          aria-selected={current === result.key}
          onpointerdown={keepFocus}
          onclick={() => choose(result)}
        >
          <span class="admin-settings-search-result-head">
            <strong>{result.label}</strong>
            <small>{result.pathLabel}</small>
          </span>
          {#if result.description}
            <span class="admin-settings-search-result-description">{result.description}</span>
          {/if}
          <code>{result.key}</code>
        </button>
      {:else}
        <div class="admin-settings-search-empty">
          {at("settings_search_no_results", {}, "No settings found")}
        </div>
      {/each}
    </div>
  {/if}
</div>
