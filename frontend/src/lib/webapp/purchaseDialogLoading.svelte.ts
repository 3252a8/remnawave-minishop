import type { Attachment } from "svelte/attachments";
import type { ApiClient, BalanceResponse } from "./publicApi.js";

type BalanceSnapshot = {
  currency?: unknown;
  sources?: ReadonlyArray<{ available?: unknown; amount_minor?: unknown }> | null;
};

/**
 * Whether the profile's balance has money the balance block could offer in
 * `currency` (the block's own test). Only then is a placeholder drawn while
 * `/balance` loads: a customer without a balance saw it appear and vanish.
 */
export function profileBalanceCovers(
  balance: BalanceSnapshot | null | undefined,
  currency: unknown
): boolean {
  const wanted = String(currency || "")
    .trim()
    .toUpperCase();
  if (!balance || !wanted) return false;
  if (
    String(balance.currency || "")
      .trim()
      .toUpperCase() !== wanted
  )
    return false;
  return (balance.sources ?? []).some(
    (item) => Boolean(item.available) && Number(item.amount_minor || 0) > 0
  );
}

export function requestDialogBalance(
  api: ApiClient["api"],
  settle: (response: BalanceResponse | null) => void
): () => void {
  const controller = new AbortController();
  void api("/balance", { signal: controller.signal, background: true }).then(
    (reply) => {
      if (!controller.signal.aborted) settle(reply.ok ? reply : null);
    },
    () => {
      if (!controller.signal.aborted) settle(null);
    }
  );
  return () => controller.abort();
}

export function createDialogBalance(
  getApi: () => ApiClient["api"] | undefined,
  getOpen: () => boolean
) {
  let response = $state<BalanceResponse | null>(null);
  let pending = $state(false);

  $effect(() => {
    const open = getOpen();
    const api = getApi();
    response = null;
    pending = Boolean(open && api);
    if (!open || !api) return;
    return requestDialogBalance(api, (reply) => {
      response = reply;
      pending = false;
    });
  });

  return {
    get response() {
      return response;
    },
    get pending() {
      return pending;
    },
  };
}

export type RememberedDialogHeight = {
  /** Holds the loading state at the last content height; nothing before it was ever shown. */
  loadingStyle(loading: boolean): string | undefined;
  /** Records the height of the dialog body whenever it shows its content. */
  track(loading: () => boolean): Attachment<HTMLElement>;
};

export function rememberDialogHeight(): RememberedDialogHeight {
  let last = $state(0);
  return {
    loadingStyle: (loading) =>
      loading && last ? `height: ${last}px; overflow: hidden;` : undefined,
    track: (loading) => (node) => {
      const observer = new ResizeObserver(() => {
        if (!loading() && node.offsetHeight) last = node.offsetHeight;
      });
      observer.observe(node);
      return () => observer.disconnect();
    },
  };
}
