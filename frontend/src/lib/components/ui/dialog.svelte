<script lang="ts">
  import { X } from "$components/ui/icons.js";
  import { Portal } from "bits-ui";
  import { cn } from "$lib/utils.js";
  import {
    focusFirstDialogControl,
    handleDialogFocusTrap,
    restoreFocusOnDialogClose,
  } from "$lib/components/dialogFocusTrap.js";
  import { glideHeight } from "$lib/components/dialogGlide.js";
  import { lockPageScroll } from "$lib/webapp/scrollLock.js";
  import type { Snippet } from "svelte";
  import { cubicOut } from "svelte/easing";
  import { prefersReducedMotion } from "svelte/motion";
  import { fade, fly } from "svelte/transition";
  import Button from "./button.svelte";
  import { dialogLookReader } from "./dialogLook";
  import ScrollArea from "./scroll-area.svelte";

  type FadeParams = Parameters<typeof fade>[1];
  type FlyParams = Parameters<typeof fly>[1];
  type ScrollType = "auto" | "always" | "scroll" | "hover";
  /** Where the card sits: centred (default), a bottom sheet, or the whole screen. */
  type DialogVariant = "center" | "sheet" | "page";
  /** How much the card moves: `smooth` is the default dialog motion. */
  type DialogMotion = "smooth" | "subtle" | "none";

  type Props = {
    open?: boolean;
    title?: string;
    description?: string;
    closeLabel?: string;
    onclose?: () => void;
    class?: string;
    scrollType?: ScrollType;
    showCloseButton?: boolean;
    /** Hosts with an async first control can defer focus until that control mounts. */
    focusOnOpen?: boolean;
    /** Refocus after a host replaces the dialog's active controls. */
    focusKey?: string;
    /** Escape transformed/scrolling ancestors when a dialog is nested in a card or dialog. */
    portal?: boolean;
    mobileFullscreen?: boolean;
    titleIcon?: Snippet;
    headerContent?: Snippet;
    /** Fixed actions after the scrollable body. */
    footer?: Snippet;
    children?: Snippet;
    variant?: DialogVariant;
    motion?: DialogMotion;
    /** Draw inside the nearest positioned ancestor (a preview box): no portal, no page scroll lock. */
    contained?: boolean;
    /** Glide the card when its content changes height instead of jumping. */
    animateHeight?: boolean;
    /** Extra attributes on the card, e.g. `data-*` hooks for themes. */
    cardAttributes?: Record<string, string | undefined>;
  };

  let {
    open = false,
    title = "",
    description = "",
    closeLabel = "Close",
    onclose = () => {},
    class: className = "",
    scrollType = "auto",
    showCloseButton = true,
    focusOnOpen = true,
    focusKey = "",
    portal = false,
    mobileFullscreen = false,
    titleIcon,
    headerContent,
    footer,
    children,
    variant: ownVariant,
    motion = "smooth",
    contained = false,
    animateHeight = false,
    cardAttributes = {},
  }: Props = $props();

  // A dialog that names no variant opens where the cabinet's theme says (dialogLook.ts).
  const readLook = dialogLookReader();
  const look = $derived(readLook?.());
  const variant = $derived<DialogVariant>(ownVariant ?? (look?.place || "center"));
  /** The theme styles the cabinet's windows: the shade under them is its own. */
  const themed = $derived(!ownVariant && Boolean(look?.styled));

  // Default dialogs keep their exact motion; checkout windows choose theirs.
  // Reduced motion leaves only fades for the new variants.
  const reducedFade = $derived(variant !== "center" || motion !== "smooth");

  function backdropTransition(): FadeParams {
    if (motion === "none") return { duration: 0 };
    return prefersReducedMotion.current
      ? { duration: reducedFade ? 160 : 0 }
      : { duration: motion === "subtle" ? 150 : 200 };
  }

  function cardIn(): FlyParams {
    if (motion === "none") return { duration: 0, y: 0 };
    if (prefersReducedMotion.current) return { duration: reducedFade ? 160 : 0, y: 0 };
    if (motion === "subtle")
      return { duration: 180, y: variant === "sheet" ? 40 : 8, easing: cubicOut };
    if (variant === "sheet") return { duration: 340, y: "100%", opacity: 1, easing: cubicOut };
    if (variant === "page") return { duration: 300, y: 28, easing: cubicOut };
    return { duration: 260, y: 16, easing: cubicOut };
  }

  function cardOut(): FlyParams {
    if (motion === "none") return { duration: 0, y: 0 };
    if (prefersReducedMotion.current) return { duration: reducedFade ? 140 : 0, y: 0 };
    if (motion === "subtle")
      return { duration: 140, y: variant === "sheet" ? 30 : 6, easing: cubicOut };
    if (variant === "sheet") return { duration: 260, y: "100%", opacity: 1, easing: cubicOut };
    return { duration: 200, y: 10, easing: cubicOut };
  }

  $effect(() => {
    if (!open || !animateHeight || !card || variant === "page") return;
    if (typeof ResizeObserver === "undefined") return;
    return glideHeight(card, () => motion);
  });

  // Dragging the sheet handle down closes it, like a native sheet.
  let dragOffset = $state(0);
  let dragStart: number | null = null;
  function handlePointerDown(event: PointerEvent) {
    if (variant !== "sheet") return;
    dragStart = event.clientY;
    (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
  }
  function handlePointerMove(event: PointerEvent) {
    if (dragStart === null) return;
    dragOffset = Math.max(0, event.clientY - dragStart);
  }
  function handlePointerUp() {
    if (dragStart === null) return;
    dragStart = null;
    const offset = dragOffset;
    dragOffset = 0;
    if (offset > 90) onclose();
  }

  let overlay = $state<HTMLDivElement | null>(null);
  let card = $state<HTMLElement | null>(null);

  // Escape and Tab are handled on the overlay, not on `window`: a dialog opened
  // from another dialog keeps its own trap, and only the one holding focus
  // reacts to the key. A contained dialog is a picture on a page: Tab goes through
  // it and on, and Escape is for whatever holds the page.
  function handleKeydown(event: KeyboardEvent) {
    if (contained) return;
    handleDialogFocusTrap(event, card, onclose);
  }
  // A control that goes with its own press (a refused file, an undone step) leaves the
  // focus to the page: the keys are still for the window that lies on top. A key pressed in
  // something over the window (a picture, a menu) is not: that is what it was meant for.
  function handleLostFocus(event: KeyboardEvent) {
    if (!open || contained || event.target !== document.body) return;
    // A picture opened from a window is the browser's own dialog, over all of these.
    if (document.querySelector("dialog[open]")) return;
    const windows = document.querySelectorAll('.dialog[aria-modal="true"]');
    if (windows[windows.length - 1] === overlay) handleDialogFocusTrap(event, card, onclose);
  }

  $effect(() => {
    if (!open || !focusOnOpen) return;
    void focusKey;
    focusFirstDialogControl(() => (open ? card : null));
  });

  function stopScrollPropagation(event: WheelEvent | TouchEvent) {
    event.stopPropagation();
    if (event.target instanceof Element && event.target.closest(".dialog-body-scroll")) return;
    event.preventDefault();
  }

  $effect(() => {
    if (!open || contained) return;
    return lockPageScroll();
  });

  // Svelte attaches `touchmove` passively, where `preventDefault()` is ignored,
  // so the guard that keeps a drag on the backdrop from scrolling the page is
  // registered by hand. Wheel stays on the markup: it is cancelable there.
  $effect(() => {
    const element = overlay;
    if (!open || !element || contained) return;
    element.addEventListener("touchmove", stopScrollPropagation, { passive: false });
    return () => element.removeEventListener("touchmove", stopScrollPropagation);
  });
</script>

<svelte:window onkeydown={handleLostFocus} />

{#if open}
  <Portal disabled={!portal || contained}>
    <div
      bind:this={overlay}
      {@attach restoreFocusOnDialogClose}
      class={[
        "dialog",
        {
          "dialog-mobile-fullscreen": mobileFullscreen,
          "dialog--sheet": variant === "sheet",
          "dialog--page": variant === "page",
          "dialog--contained": contained,
        },
      ]}
      data-theme-dialog={themed ? "" : undefined}
      role="dialog"
      aria-modal={contained ? undefined : "true"}
      aria-label={title}
      tabindex="-1"
      onwheel={contained ? undefined : stopScrollPropagation}
      onkeydown={handleKeydown}
    >
      <button
        class="dialog-backdrop"
        type="button"
        tabindex={contained ? -1 : undefined}
        aria-label={closeLabel}
        onclick={onclose}
        in:fade={backdropTransition()}
        out:fade={backdropTransition()}
      ></button>
      <section
        bind:this={card}
        class={cn("dialog-card", footer && "dialog-card-with-footer", className)}
        data-part={variant === "sheet" ? "sheet" : "dialog"}
        data-part-base={variant === "sheet" ? "sheet" : "dialog"}
        data-dialog-title={headerContent ? title : undefined}
        {...cardAttributes}
        style={[cardAttributes.style, dragOffset ? `translate: 0 ${dragOffset}px` : ""]
          .filter(Boolean)
          .join("; ") || undefined}
        in:fly={cardIn()}
        out:fly={cardOut()}
      >
        {#if variant === "sheet"}
          <div
            class="dialog-sheet-handle"
            aria-hidden="true"
            onpointerdown={handlePointerDown}
            onpointermove={handlePointerMove}
            onpointerup={handlePointerUp}
            onpointercancel={handlePointerUp}
          ></div>
        {/if}
        <div
          class={[
            "dialog-head",
            { "dialog-head-custom": headerContent, "dialog-head-no-close": !showCloseButton },
          ]}
        >
          <div class={["dialog-title-block", { "dialog-title-with-icon": titleIcon }]}>
            {#if headerContent}
              {@render headerContent()}
            {:else}
              {#if titleIcon}
                <span class="dialog-title-icon" aria-hidden="true">
                  {@render titleIcon()}
                </span>
              {/if}
              <div class="dialog-title-copy">
                {#if title}<h2>{title}</h2>{/if}
                {#if description}<p>{description}</p>{/if}
              </div>
            {/if}
          </div>
          {#if showCloseButton}
            <Button
              class="dialog-close-button"
              variant="icon"
              size="icon"
              onclick={onclose}
              aria-label={closeLabel}
            >
              <X size={18} />
            </Button>
          {/if}
        </div>
        <ScrollArea
          class="dialog-body-scroll scroll-area--dialog"
          maxHeight="none"
          type={scrollType}
        >
          {@render children?.()}
        </ScrollArea>
        {#if footer}
          <div class="dialog-footer">{@render footer()}</div>
        {/if}
      </section>
    </div>
  </Portal>
{/if}

<style>
  .dialog-card-with-footer {
    grid-template-rows: auto minmax(0, 1fr) auto;
  }
  .dialog-footer {
    min-width: 0;
  }
  /* On its way to a new height a window is shorter than its content for a moment. */
  :global([data-gliding] .scroll-area__scrollbar) {
    visibility: hidden;
  }
</style>
