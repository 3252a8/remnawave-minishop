import type { Attachment } from "svelte/attachments";
import type { ApiClient, BalanceResponse } from "./publicApi.js";

// A purchase dialog used to grow twice: the options skeleton was replaced by
// content of another height, then the balance block requested `/balance` on
// its own and slid in. The balance is now requested as the dialog opens, next
// to the options, and the dialog keeps the height its content had last time
// while it loads again.

/** How long the options may wait for the balance before the block loads it itself. */
export const DIALOG_BALANCE_WAIT_MS = 2_000;

export type DialogBalance = {
  /** For PartnerBalanceDiscount: `undefined` lets the block load the balance itself. */
  readonly response: BalanceResponse | null | undefined;
  readonly complete: boolean;
  /** The balance arrived, failed or took too long: the content may render. */
  readonly settled: boolean;
};

/**
 * Requests the balance once. `settle` runs exactly once: with the response, or
 * with `undefined` when the request failed or took longer than `waitMs`, so the
 * block loads the balance itself as before. Returns a function that cancels.
 */
export function requestDialogBalance(
  api: ApiClient["api"],
  settle: (response: BalanceResponse | undefined) => void,
  waitMs = DIALOG_BALANCE_WAIT_MS
): () => void {
  let done = false;
  const finish = (response: BalanceResponse | undefined) => {
    if (done) return;
    done = true;
    clearTimeout(timer);
    settle(response);
  };
  const timer = setTimeout(() => finish(undefined), waitMs);
  void api("/balance").then(
    (reply) => finish(reply as BalanceResponse),
    () => finish(undefined)
  );
  return () => {
    done = true;
    clearTimeout(timer);
  };
}

export function createDialogBalance(
  getApi: () => ApiClient["api"] | undefined,
  getOpen: () => boolean
): DialogBalance {
  let response = $state<BalanceResponse | null | undefined>(undefined);
  let settled = $state(false);

  $effect(() => {
    const open = getOpen();
    const api = getApi();
    response = undefined;
    settled = !open || !api;
    if (!open || !api) return;
    return requestDialogBalance(api, (reply) => {
      response = reply;
      settled = true;
    });
  });

  return {
    get response() {
      return response;
    },
    get complete() {
      return response !== undefined;
    },
    get settled() {
      return settled;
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
