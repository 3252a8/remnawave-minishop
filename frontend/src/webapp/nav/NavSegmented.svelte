<script lang="ts">
  import { AttentionDot } from "$components/ui/index.js";
  import { navFit } from "$lib/webapp/navFit";
  import type { NavEntry } from "$lib/webapp/navItems";
  import NavIcon from "./NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // The switch in the header: the items in a capsule as wide as they need, up to the
  // margins of the screen (lib/webapp/navFit.ts makes them fit). Labels follow the theme
  // (`data-nav-labels`); the name stays for screen readers.
  let { entries, t }: { entries: readonly NavEntry[]; t: Translate } = $props();
</script>

<nav class="nav-seg" data-part="nav" aria-label={t("wa_navigation")} {@attach navFit}>
  {#each entries as entry (entry.id)}
    <button
      data-part="nav.item"
      data-nav-item={entry.id}
      data-state={entry.current ? "current" : undefined}
      class={{ active: entry.current || entry.parent, "has-active-child": entry.parent }}
      type="button"
      aria-label={entry.label}
      aria-current={entry.current ? "page" : undefined}
      title={entry.label}
      onclick={entry.select}
    >
      {#if entry.attention}<AttentionDot class="nav-attention-dot" />{/if}
      <NavIcon name={entry.icon} size={20} />
      <span class="nav-label">{entry.label}</span>
    </button>
  {/each}
</nav>
