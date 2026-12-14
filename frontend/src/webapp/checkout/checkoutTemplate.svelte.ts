/**
 * The checkout template of this page and the code that draws it.
 *
 * Most shops sell in the classic windows, so the templated ones live in a chunk
 * of their own. A shop with a template starts loading it right after the first
 * frame; a purchase opened before it is there waits for it, so it never opens
 * classic and changes. When the chunk cannot be loaded (no network, files of an
 * older deploy), the purchase opens in the classic window and stays there until
 * the page is loaded again.
 */
import { tick } from "svelte";
import type { CheckoutLayout } from "$lib/checkout/layout.js";

/** The chunk: every component and helper only a templated window uses. */
export type CheckoutWindows = typeof import("./checkoutWindows.js");

type LoaderOptions = {
  load: () => Promise<CheckoutWindows>;
  /** Calls back once the first frame is on screen. */
  afterFirstFrame?: (run: () => void) => void;
  /** Pause before the second attempt; a waiting purchase skips it. */
  retryDelayMs?: number;
  /** How long an opened purchase waits for the chunk. */
  patienceMs?: number;
};

const RETRY_DELAY_MS = 1500;
const PATIENCE_MS = 5000;

/** A hidden page draws no frames, so a timer stands in for the first one. */
function onFirstFrame(run: () => void): void {
  let started = false;
  const start = () => {
    if (started) return;
    started = true;
    run();
  };
  window.requestAnimationFrame(() => window.setTimeout(start));
  window.setTimeout(start, 500);
}

/** `null`, the built-in "classic" and anything that is not a template need no chunk. */
function hasTemplate(config: unknown): boolean {
  const raw = (config as { checkoutLayout?: unknown } | null | undefined)?.checkoutLayout;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return false;
  return String((raw as { key?: unknown }).key || "").trim() !== "classic";
}

export function createCheckoutTemplate({
  load,
  afterFirstFrame = onFirstFrame,
  retryDelayMs = RETRY_DELAY_MS,
  patienceMs = PATIENCE_MS,
}: LoaderOptions) {
  let windows = $state.raw<CheckoutWindows | null>(null);
  let layout = $state.raw<CheckoutLayout | null>(null);
  let pending = $state(false);
  let config: unknown = null;
  let loading = false;
  let waited = $state(false);
  let skipPause = () => {};
  let patience: ReturnType<typeof setTimeout> | undefined;

  function pause(): Promise<void> {
    if (waited) return Promise.resolve();
    return new Promise((resolve) => {
      skipPause = resolve;
      setTimeout(resolve, retryDelayMs);
    });
  }

  function fallBack(): void {
    clearTimeout(patience);
    pending = false;
  }

  async function settle(loaded: CheckoutWindows): Promise<void> {
    // Too late: the purchase is already open in the classic window.
    if (!pending) return;
    clearTimeout(patience);
    const template = loaded.checkoutLayoutFromConfig(config);
    if (template) {
      provide(loaded);
      layout = template;
      loaded.preloadCheckoutImages(template);
      // The windows are drawn closed first, so a waiting one opens with its motion.
      await tick();
    }
    pending = false;
  }

  async function fetchWindows(): Promise<void> {
    if (loading || !pending) return;
    loading = true;
    try {
      await settle(await load().catch(() => pause().then(load)));
    } catch (error) {
      console.warn("checkout template is unavailable, using the classic window", error);
      fallBack();
    }
  }

  /** Hands over windows that are already here, as the template editor's preview has them. */
  function provide(loaded: CheckoutWindows): void {
    loaded.installCheckoutStyles();
    windows = loaded;
  }

  return {
    provide,
    /** Reads the template of the page's config and loads its windows in the background. */
    start(pageConfig: unknown): void {
      if (!hasTemplate(pageConfig)) return;
      config = pageConfig;
      pending = true;
      afterFirstFrame(() => void fetchWindows());
    },
    /** A purchase is opened: load now and wait only so long. */
    want(): void {
      if (!pending || waited) return;
      waited = true;
      patience = setTimeout(fallBack, patienceMs);
      skipPause();
      void fetchWindows();
    },
    get windows(): CheckoutWindows | null {
      return windows;
    },
    get layout(): CheckoutLayout | null {
      return layout;
    },
    get pending(): boolean {
      return pending;
    },
    /** A purchase was asked for and its window is still on the way. */
    get waiting(): boolean {
      return waited && pending;
    },
  };
}

const template = createCheckoutTemplate({ load: () => import("./checkoutWindows.js") });

export const startCheckoutTemplate = template.start;
export const provideCheckoutWindows = template.provide;

/** The active template, or null when the classic windows should be drawn. */
export function activeCheckoutLayout(): CheckoutLayout | null {
  return template.layout;
}

/** The code of the templated windows; null in a classic shop and until it is loaded. */
export function checkoutWindows(): CheckoutWindows | null {
  return template.windows;
}

/** Somebody pressed "buy" and looks at the page: it has to say that it heard. */
export function checkoutIsWaiting(): boolean {
  return template.waiting;
}

/**
 * When a purchase window may open: at once, or as soon as it is known how to draw it.
 * Call it while the component is being created.
 */
export function createCheckoutOpening(wanted: () => boolean): { readonly open: boolean } {
  $effect(() => {
    if (wanted()) template.want();
  });
  return {
    get open() {
      return wanted() && !template.pending;
    },
  };
}
