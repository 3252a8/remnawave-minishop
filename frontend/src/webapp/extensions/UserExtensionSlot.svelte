<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import type { UserExtensionPlugin, UserExtensionView } from "$lib/webapp/extensionHost";
  import { cleanBox, type SlotBox } from "$lib/webapp/extensionSlotMemory";
  import type { UserCompositionContext } from "./compositionContext";
  import UserPluginHost from "./UserPluginHost.svelte";

  let {
    plugin,
    view,
    composition,
    context = {},
    children,
    reserve = null,
    onsettle,
  }: {
    plugin: UserExtensionPlugin;
    view: UserExtensionView;
    composition: UserCompositionContext;
    context?: Record<string, unknown>;
    children?: Snippet;
    /** The place this block had last time (extensionSlotMemory.ts). */
    reserve?: SlotBox | null;
    /** The block's box once drawn, or null when it stays empty. */
    onsettle?: (box: SlotBox | null) => void;
  } = $props();
  let status = $state<"loading" | "ready" | "failed">("loading");
  let empty = $state(true);

  // The remembered place is kept until the block is drawn, the plugin fails,
  // or the block stays empty for a while after the plugin has mounted (its own
  // request may still be on the way).
  const SETTLE_AFTER_READY_MS = 2500;
  const MAX_RESERVE_MS = 6000;
  const reservedHeight = untrack(() => reserve?.h ?? 0);
  let reserved = $state(reservedHeight > 0);
  const createdAt = performance.now();

  function release(box: SlotBox | null) {
    reserved = false;
    onsettle?.(box);
  }

  $effect(() => {
    if (!reserved) return;
    if (status === "failed") {
      release(null);
      return;
    }
    const wait =
      status === "ready"
        ? SETTLE_AFTER_READY_MS
        : Math.max(0, MAX_RESERVE_MS - (performance.now() - createdAt));
    const timer = setTimeout(() => {
      if (empty) release(null);
      else reserved = false;
    }, wait);
    return () => clearTimeout(timer);
  });

  function isVisible(node: Node) {
    if (node instanceof Element) return !node.hasAttribute("hidden");
    return node.nodeType === Node.TEXT_NODE && Boolean(node.textContent?.trim());
  }

  function measure(section: HTMLElement) {
    if (!onsettle || empty || reserved) return;
    const style = getComputedStyle(section);
    const box = cleanBox({
      h: section.getBoundingClientRect().height,
      mt: style.marginTop,
      mb: style.marginBottom,
    });
    if (box) onsettle(box);
  }

  function watchContent(section: HTMLElement) {
    let drawn = false;
    const update = () => {
      const hasContent = Array.from(section.childNodes).some((node) => {
        if (node instanceof HTMLElement && node.classList.contains("plugin-host"))
          return !node.hidden && Array.from(node.childNodes).some(isVisible);
        return isVisible(node);
      });
      empty = !hasContent;
      if (hasContent) {
        drawn = true;
        reserved = false;
      } else if (drawn) {
        drawn = false;
        onsettle?.(null);
      }
    };
    const observer = new MutationObserver(update);
    observer.observe(section, {
      childList: true,
      subtree: true,
      characterData: true,
      attributeFilter: ["hidden"],
    });
    update();
    // Sizes are remembered only by points that keep places (UserExtensionPoint).
    // Read without tracking: the attachment must not restart when the callback does.
    const resize =
      untrack(() => onsettle) && typeof ResizeObserver === "function"
        ? new ResizeObserver(() => measure(section))
        : null;
    resize?.observe(section);
    return () => {
      observer.disconnect();
      resize?.disconnect();
    };
  }
</script>

{#if composition.client}
  <section
    class="extension-content"
    hidden={empty && !reserved}
    data-reserved={reserved ? "" : undefined}
    aria-busy={reserved ? "true" : undefined}
    style:min-height={reserved ? `${reservedHeight}px` : undefined}
    {@attach watchContent}
    aria-label={view.i18nKey ? composition.t(view.i18nKey, {}, view.label) : view.label}
  >
    <UserPluginHost
      {plugin}
      {view}
      client={composition.client}
      t={composition.t}
      language={composition.language}
      routePrefix={composition.routePrefix}
      context={{
        ...composition.context,
        ...context,
        target: view.target,
        viewId: view.id,
        parent: view.parent,
      }}
      bind:status
    />
  </section>
{/if}
{#if status !== "ready"}{@render children?.()}{/if}

<style>
  .extension-content {
    display: grid;
    gap: 1rem;
    min-width: 0;
    margin-block: 1rem;
  }
  .extension-content[hidden] {
    display: none;
  }
</style>
