<script lang="ts">
  import { ChevronUp, Menu, Shield } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import { handleDialogFocusTrap } from "$lib/components/dialogFocusTrap.js";
  import type { NavEntry } from "$lib/webapp/navItems";
  import { backCloses, openOverlay } from "$lib/webapp/navOverlay";
  import { dim, pullDown, raise, swipeUp } from "$lib/webapp/navSheet";
  import NavIcon from "./NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // The sheet: a button at the bottom names the open section; a tap or a swipe up raises
  // the sections over the screen, where the thumb is. A choice, a pull down, a tap beside,
  // Escape or «Back» lowers it, and the focus goes back to the button.
  let {
    entries,
    isAdmin = false,
    onAdmin = () => {},
    open = $bindable(false),
    t,
  }: {
    entries: readonly NavEntry[];
    isAdmin?: boolean;
    onAdmin?: () => void;
    open?: boolean;
    t: Translate;
  } = $props();

  let root = $state<HTMLElement | null>(null);
  let toggle = $state<HTMLButtonElement | null>(null);
  let panel = $state<HTMLElement | null>(null);
  const here = $derived(entries.find((entry) => entry.current || entry.parent));
  // The dot on the button is for the sections one cannot see now.
  const attention = $derived(entries.some((entry) => entry.attention && entry !== here));
  const name = $derived(here?.label || t("wa_nav_menu"));
  const sheetId = "nav-sheet";
  /** Leaves the step in the history an open sheet took, then does what is asked. */
  let leave: (then?: () => void) => void = (then) => then?.();

  const close = () => (open = false);
  function choose(select: () => void) {
    open = false;
    leave(select);
  }
  function sheet(element: HTMLElement) {
    const step = backCloses(close);
    leave = step;
    const restore = openOverlay(element, {
      shell: root?.parentElement ?? null,
      opener: toggle,
      close,
    });
    return () => {
      step();
      restore();
    };
  }
</script>

<div class="nav-sheet-menu" data-part="nav" bind:this={root}>
  <button
    bind:this={toggle}
    class="nav-sheet-toggle"
    data-part="nav.toggle"
    data-nav-here={here?.id}
    type="button"
    aria-label={`${name}. ${open ? t("wa_nav_menu_close") : t("wa_nav_menu_open")}`}
    aria-haspopup="dialog"
    aria-expanded={open}
    aria-controls={sheetId}
    onclick={() => (open = !open)}
    {@attach swipeUp(() => (open = true))}
  >
    {#if here}<NavIcon name={here.icon} />{:else}<Menu size={21} />{/if}
    <span class="nav-label">{name}</span>
    {#if attention}<AttentionDot class="nav-attention-dot" />{/if}
    <ChevronUp class="nav-sheet-arrow" size={18} />
  </button>
  {#if open}
    <button
      class="nav-scrim"
      type="button"
      tabindex="-1"
      aria-label={t("wa_nav_menu_close")}
      onclick={close}
      transition:dim
    ></button>
    <div
      id={sheetId}
      bind:this={panel}
      class="nav-sheet"
      data-part="nav.sheet"
      role="dialog"
      aria-modal="true"
      aria-label={t("wa_navigation")}
      tabindex="-1"
      onkeydown={(event) => handleDialogFocusTrap(event, panel, close)}
      {@attach sheet}
      {@attach pullDown(close)}
      transition:raise
    >
      <button
        class="nav-sheet-handle"
        type="button"
        aria-label={t("wa_nav_menu_close")}
        onclick={close}
      ></button>
      <div class="nav-sheet-items">
        {#each entries as entry (entry.id)}
          <button
            data-part="nav.item"
            data-nav-item={entry.id}
            data-state={entry.current ? "current" : undefined}
            class={{ active: entry.current || entry.parent, "has-active-child": entry.parent }}
            type="button"
            aria-current={entry.current ? "page" : undefined}
            onclick={() => choose(entry.select)}
          >
            <NavIcon name={entry.icon} />
            <span class="nav-label">{entry.label}</span>
            {#if entry.attention}<AttentionDot class="nav-attention-dot" />{/if}
          </button>
        {/each}
        {#if isAdmin}
          <button data-part="nav.item" data-nav-admin type="button" onclick={() => choose(onAdmin)}>
            <Shield size={21} />
            <span class="nav-label">{t("wa_nav_admin", {}, "Admin panel")}</span>
          </button>
        {/if}
      </div>
    </div>
  {/if}
</div>
