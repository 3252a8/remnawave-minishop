<script lang="ts">
  import { Menu, X } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import type { NavEntry } from "$lib/webapp/navItems";
  import { fanPlaces } from "$lib/webapp/navFan";
  import { openOverlay } from "$lib/webapp/navOverlay";
  import NavIcon from "./NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // The round button: it opens the items in a fan above it (lib/webapp/navFan.ts).
  // While the fan is open the screen under it is inert; Escape, a tap on the shade or
  // a choice close it and the focus goes back to the button.
  let {
    entries,
    open = $bindable(false),
    t,
  }: {
    entries: readonly NavEntry[];
    open?: boolean;
    t: Translate;
  } = $props();

  let root = $state<HTMLElement | null>(null);
  let toggle = $state<HTMLButtonElement | null>(null);
  const places = $derived(fanPlaces(entries.length));
  const attention = $derived(entries.some((entry) => entry.attention));
  const fanId = "nav-fab-fan";

  function close() {
    open = false;
  }
  function choose(entry: NavEntry) {
    open = false;
    entry.select();
  }
  function fan(element: HTMLElement) {
    return openOverlay(element, { shell: root?.parentElement ?? null, opener: toggle, close });
  }
</script>

<div class="nav-fab-menu" data-part="nav" bind:this={root}>
  {#if open}
    <button
      class="nav-scrim"
      type="button"
      tabindex="-1"
      aria-label={t("wa_nav_menu_close")}
      onclick={close}
    ></button>
  {/if}
  <div class="nav-fab">
    {#if open}
      <div
        id={fanId}
        class="nav-fab-fan"
        data-part="nav.sheet"
        role="dialog"
        aria-modal="true"
        aria-label={t("wa_navigation")}
        {@attach fan}
      >
        {#each entries as entry, index (entry.id)}
          <button
            data-part="nav.item"
            data-nav-item={entry.id}
            data-state={entry.current ? "current" : undefined}
            class={{ active: entry.current || entry.parent }}
            type="button"
            aria-current={entry.current ? "page" : undefined}
            title={entry.label}
            style={`--fan-x: ${places[index]?.x ?? 0}px; --fan-y: ${places[index]?.y ?? 0}px`}
            onclick={() => choose(entry)}
          >
            {#if entry.attention}<AttentionDot class="nav-attention-dot" />{/if}
            <NavIcon name={entry.icon} />
            <span class="nav-label">{entry.label}</span>
          </button>
        {/each}
      </div>
    {/if}
    <button
      bind:this={toggle}
      class={["nav-fab-toggle", { "attention-wrap": attention && !open }]}
      data-part="nav.toggle"
      type="button"
      aria-label={open ? t("wa_nav_menu_close") : t("wa_nav_menu_open")}
      aria-expanded={open}
      aria-controls={fanId}
      onclick={() => (open = !open)}
    >
      {#if attention && !open}<AttentionDot class="nav-attention-dot" />{/if}
      {#if open}<X size={24} />{:else}<Menu size={24} />{/if}
    </button>
  </div>
</div>
