<script lang="ts">
  import { CHECKOUT_SCENARIOS, type CheckoutScenario } from "$lib/checkout/layout";
  import { BASE_SCREEN, type CheckoutEditorStep } from "$lib/admin/checkoutScreens";
  import type { Translate } from "$lib/webapp/types";
  import { STEP_ICONS } from "./checkoutIcons";
  import type { CheckoutLabels } from "./checkoutLabels";

  // What the screens share and the screens themselves. The second line says whether a
  // screen repeats purchase; on a narrow editor the list is a line to scroll.
  let {
    at,
    labels,
    step,
    changed,
    errorStep = null,
    plain = false,
    compact = false,
    onselect,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    step: CheckoutEditorStep;
    /** The screens that differ from purchase. */
    changed: Record<CheckoutScenario, boolean>;
    errorStep?: CheckoutEditorStep | null;
    /** Classic: its screens have nothing of their own. */
    plain?: boolean;
    /** Only the icons, to leave room for a wide preview; a name shows under the pointer. */
    compact?: boolean;
    onselect: (step: CheckoutEditorStep) => void;
  } = $props();

  const headingId = $props.id();
  function stateOf(screen: CheckoutScenario): string {
    if (screen === BASE_SCREEN) return at("checkout_layout_screen_base");
    return changed[screen] && !plain
      ? at("checkout_layout_screen_changed")
      : at("checkout_layout_screen_same");
  }
  function keepVisible(node: HTMLElement) {
    // The chosen screen stays in sight while the list is a scrolling line.
    $effect(() => {
      const current = node.querySelector<HTMLElement>(`[data-step="${step}"]`);
      if (!current || node.scrollWidth <= node.clientWidth) return;
      node.scrollTo({ left: current.offsetLeft - (node.clientWidth - current.offsetWidth) / 2 });
    });
  }
  // The edge behind which there are more screens fades out.
  let before = $state(false);
  let after = $state(false);
  function watchEdges(node: HTMLElement) {
    const look = () => {
      before = node.scrollLeft > 2;
      after = node.scrollLeft + node.clientWidth < node.scrollWidth - 2;
    };
    node.addEventListener("scroll", look, { passive: true });
    const size = new ResizeObserver(look);
    size.observe(node);
    return () => {
      node.removeEventListener("scroll", look);
      size.disconnect();
    };
  }
</script>

{#snippet entry(item: CheckoutEditorStep, name: string, line: string)}
  {const Icon = $derived(STEP_ICONS[item])}
  <button
    type="button"
    class={["cb-rail-item", { "has-error": errorStep === item }]}
    data-step={item}
    title={compact ? [name, line].filter(Boolean).join(" · ") : undefined}
    aria-current={step === item ? "page" : undefined}
    onclick={() => onselect(item)}
  >
    <Icon size={18} aria-hidden="true" />
    <span>{name}</span>
    {#if line}<small
        data-step-state
        class={{
          "is-changed": item !== "template" && item !== BASE_SCREEN && changed[item] && !plain,
        }}>{line}</small
      >{/if}
  </button>
{/snippet}

<nav
  class={["cb-rail", { "is-compact": compact, "has-before": before, "has-after": after }]}
  aria-label={at("checkout_layout_screens")}
  {@attach keepVisible}
  {@attach watchEdges}
>
  {@render entry(
    "template",
    at("checkout_layout_step_template"),
    plain ? "" : at("checkout_layout_step_template_about")
  )}
  <p id={headingId}>{at("checkout_layout_screens")}</p>
  {#each CHECKOUT_SCENARIOS as screen (screen)}
    {@render entry(screen, labels.scenarios[screen].short, stateOf(screen))}
  {/each}
</nav>

<style>
  .cb-rail {
    display: grid;
    align-content: start;
    gap: 2px;
    min-width: 0;
    padding: 20px 12px;
    border-right: 1px solid var(--admin-border);
    overflow-y: auto;
  }
  .cb-rail p {
    margin: 16px 12px 6px;
    color: var(--admin-muted);
    font-size: 12px;
  }
  .cb-rail-item {
    display: grid;
    grid-template-columns: 20px minmax(0, 1fr);
    align-items: center;
    gap: 0 12px;
    min-height: 44px;
    padding: 8px 12px;
    border: 1px solid transparent;
    border-radius: 11px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  .cb-rail-item :global(svg) {
    color: var(--admin-muted);
  }
  .cb-rail-item:hover {
    background: color-mix(in srgb, var(--admin-surface-2) 60%, transparent);
  }
  .cb-rail-item[aria-current] {
    background: var(--admin-surface-2);
  }
  .cb-rail-item[aria-current] :global(svg) {
    color: var(--accent);
  }
  .cb-rail-item.has-error {
    border-color: var(--danger);
  }
  .cb-rail-item:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -2px;
  }
  .cb-rail-item small {
    grid-column: 2;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 400;
  }
  .cb-rail-item small.is-changed {
    color: color-mix(in srgb, var(--accent) 70%, var(--admin-text));
  }
  @media (min-width: 1180px) {
    /* The words go out where they stand, and the icons do not move. */
    .cb-rail {
      grid-template-columns: minmax(0, 1fr);
      overflow-x: hidden;
    }
    .cb-rail :is(p, span, small) {
      transition: opacity 160ms ease;
      white-space: nowrap;
    }
    .cb-rail.is-compact :is(p, span, small) {
      opacity: 0;
    }
    .cb-rail-item {
      position: relative;
      overflow: hidden;
    }
    /* What the hidden words say in colour: this screen differs from purchase. */
    .cb-rail.is-compact .cb-rail-item:has(.is-changed)::after {
      position: absolute;
      top: 8px;
      right: 8px;
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--accent);
      content: "";
    }
  }
  @media (max-width: 1179px) {
    .cb-rail {
      position: relative;
      display: flex;
      gap: 6px;
      padding: 10px 16px;
      border-right: 0;
      border-bottom: 1px solid var(--admin-border);
      overflow: auto hidden;
      scrollbar-width: none;
      mask-image: linear-gradient(
        90deg,
        transparent,
        #000 var(--cb-fade-before, 0px),
        #000 calc(100% - var(--cb-fade-after, 0px)),
        transparent
      );
    }
    .cb-rail.has-before {
      --cb-fade-before: 40px;
    }
    .cb-rail.has-after {
      --cb-fade-after: 56px;
    }
    .cb-rail p {
      display: none;
    }
    .cb-rail-item {
      flex: none;
      min-height: 52px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .cb-rail-item,
    .cb-rail :is(p, span, small) {
      transition: none;
    }
  }
</style>
