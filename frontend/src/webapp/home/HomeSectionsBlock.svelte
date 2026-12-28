<script lang="ts">
  import { AttentionDot } from "$components/ui/index.js";
  import { cabinetNav } from "$lib/webapp/navContext";
  import NavIcon from "../nav/NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // The cabinet's sections as tiles on the home screen: instead of the menu where there is
  // none (`launcher`), beside any other when the theme lists the block (homeLayout.ts). The
  // items and their order are the menu's (lib/webapp/navItems.ts); the home screen itself is
  // not among the tiles.
  let { t }: { t: Translate } = $props();

  const nav = cabinetNav();
  const tiles = $derived(nav?.entries.filter((entry) => entry.id !== "home") ?? []);
</script>

{#if tiles.length}
  <nav class="home-sections" data-part="nav" aria-label={t("wa_navigation")}>
    {#each tiles as entry (entry.id)}
      <button data-part="nav.tile" data-nav-item={entry.id} type="button" onclick={entry.select}>
        {#if entry.attention}<AttentionDot class="nav-attention-dot" />{/if}
        <NavIcon name={entry.icon} size={24} />
        <span>{entry.label}</span>
      </button>
    {/each}
  </nav>
{/if}
