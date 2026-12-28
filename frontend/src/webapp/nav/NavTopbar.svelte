<script lang="ts">
  import { Shield } from "$components/ui/icons.js";
  import { AttentionDot } from "$components/ui/index.js";
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import { navFit } from "$lib/webapp/navFit";
  import type { NavEntry } from "$lib/webapp/navItems";
  import NavIcon from "./NavIcon.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // The bar on top of a computer: the logo and the items in a capsule in the middle,
  // the admin panel last for an administrator.
  let {
    entries,
    brand = {},
    brandTitle = "",
    isAdmin = false,
    onAdmin = () => {},
    t,
  }: {
    entries: readonly NavEntry[];
    brand?: Record<string, unknown>;
    brandTitle?: string;
    isAdmin?: boolean;
    onAdmin?: () => void;
    t: Translate;
  } = $props();

  const adminLabel = $derived(t("wa_nav_admin", {}, "Admin panel"));
</script>

<nav class="nav-topbar" data-part="nav" aria-label={t("wa_navigation")} {@attach navFit}>
  <div class="nav-topbar-brand" data-part="nav.brand" aria-hidden="true">
    <BrandMark {brand} />
    <strong>{brandTitle}</strong>
  </div>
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
      <NavIcon name={entry.icon} size={18} />
      <span class="nav-label">{entry.label}</span>
    </button>
  {/each}
  {#if isAdmin}
    <button
      data-part="nav.item"
      type="button"
      aria-label={adminLabel}
      title={adminLabel}
      onclick={onAdmin}
    >
      <Shield size={18} />
      <span class="nav-label">{adminLabel}</span>
    </button>
  {/if}
</nav>
