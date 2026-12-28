<script lang="ts">
  import type { Snippet } from "svelte";
  import { Check } from "$components/ui/icons.js";

  // One card of an appearance library (themes, checkout templates): a picture, the
  // mark of the one the shop shows, the name, a line about it, where it comes from and
  // the library's own actions. `size` keeps each library as it was drawn: the themes
  // are denser (sm), the templates roomier (md).
  let {
    size,
    title,
    description,
    source,
    active,
    activeLabel,
    class: className = "",
    attributes = {},
    preview,
    badge,
    children,
    actions,
  }: {
    size: "sm" | "md";
    title: string;
    description: string;
    source: string;
    active: boolean;
    activeLabel: string;
    class?: string | (string | false | null | undefined)[];
    /** Data attributes of the card: what it is, for themes and tests. */
    attributes?: Record<string, string | undefined>;
    preview: Snippet;
    /** Beside the name: a version, for example. */
    badge?: Snippet;
    /** Between the source and the actions: states and settings of the library's own. */
    children?: Snippet;
    actions: Snippet;
  } = $props();
</script>

<article
  class={[["builder-card", className], { "is-marked": active }]}
  data-size={size}
  {...attributes}
>
  <div class="builder-card-preview">
    {@render preview()}
    {#if active}<span class="builder-card-active"><Check size={12} />{activeLabel}</span>{/if}
  </div>
  <div class="builder-card-body">
    <div class="builder-card-title">
      <h4>{title}</h4>
      {@render badge?.()}
    </div>
    <p class="builder-card-description">{description}</p>
    <small class="builder-card-source" title={size === "sm" ? source : undefined}>{source}</small>
    {@render children?.()}
    {@render actions()}
  </div>
</article>

<style>
  .builder-card {
    display: flex;
    flex-direction: column;
    min-width: 0;
    overflow: hidden;
    border: 1px solid var(--admin-border);
    border-radius: 14px;
    background: var(--admin-surface);
    /* Inactive cards are choices, not disabled items: full contrast, and only the
       accent border marks the active one. */
    transition: border-color 160ms ease;
  }
  .builder-card[data-size="sm"] {
    border-radius: 12px;
  }
  .builder-card:hover {
    border-color: var(--admin-border-strong);
  }
  .builder-card.is-marked {
    border-color: color-mix(in srgb, var(--accent) 70%, var(--admin-border));
  }
  .builder-card[data-size="sm"].is-marked {
    border-color: color-mix(in srgb, var(--accent) 65%, var(--admin-border));
  }
  .builder-card-preview {
    position: relative;
    border-bottom: 1px solid var(--admin-border);
  }
  .builder-card[data-size="md"] .builder-card-preview {
    display: flex;
    align-items: flex-end;
    justify-content: center;
    height: 190px;
    background: var(--admin-bg);
  }
  .builder-card-active {
    position: absolute;
    top: 10px;
    left: 10px;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 9px;
    border-radius: 8px;
    background: var(--accent);
    color: var(--accent-contrast);
    font-size: 12px;
    font-weight: 700;
  }
  /* White over the shop's bright accent is not read in the light scheme (base.css). */
  :global(.theme-variant-light) .builder-card-active {
    background: color-mix(in srgb, var(--accent) 50%, #000000);
    color: #ffffff;
  }
  .builder-card[data-size="sm"] .builder-card-active {
    padding: 6px 10px;
    border: 1px solid color-mix(in srgb, var(--accent) 72%, var(--admin-bg));
    border-radius: 6px;
    box-shadow: 0 3px 12px color-mix(in srgb, var(--accent) 28%, transparent);
    font-size: 11px;
  }
  .builder-card[data-size="sm"] .builder-card-active :global(svg) {
    color: currentColor;
    stroke-width: 2.8;
  }
  .builder-card-body {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
    padding: 16px;
  }
  .builder-card[data-size="sm"] .builder-card-body {
    gap: 0;
  }
  /* Keep the same actions together in both libraries, even on a narrow phone. */
  .builder-card-body > :global(.cb-card-actions) {
    container: card-actions / inline-size;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 6px;
    min-width: 0;
    margin-top: auto;
  }
  .builder-card[data-size="md"] :global(.cb-card-actions) {
    padding-top: 8px;
  }
  .builder-card-body :global(.cb-card-main),
  .builder-card-body :global(.cb-card-tools) {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .builder-card-body :global(.cb-card-tools) {
    margin-inline-start: auto;
  }
  @container card-actions (width < 310px) {
    .builder-card-body :global(.cb-card-main),
    .builder-card-body :global(.cb-card-tools) {
      gap: 3px;
    }
    .builder-card-body :global(.cb-card-actions .admin-btn-sm) {
      padding-inline: 4px;
      gap: 4px;
    }
  }
  .builder-card-title h4 {
    margin: 0;
    font-size: 14px;
  }
  .builder-card[data-size="md"] .builder-card-title h4 {
    font-size: 15px;
    font-weight: 700;
    overflow-wrap: anywhere;
  }
  .builder-card[data-size="sm"] .builder-card-title {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .builder-card-description {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .builder-card[data-size="sm"] .builder-card-description {
    margin: 10px 0;
    min-height: 38px;
    font-size: 11px;
    line-height: 1.7;
  }
  .builder-card-source {
    color: var(--admin-muted);
    font-size: 12px;
    opacity: 0.85;
  }
  .builder-card[data-size="sm"] .builder-card-source {
    display: block;
    margin-bottom: 15px;
    overflow: hidden;
    color: var(--admin-dim, var(--admin-muted));
    font-size: 10px;
    opacity: 1;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  @media (max-width: 650px) {
    .builder-card[data-size="sm"] .builder-card-description {
      min-height: 0;
    }
  }
</style>
