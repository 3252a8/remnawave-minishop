/**
 * The server's quote of what is chosen in the purchase window: the price and
 * the end date the payment will use. A new choice drops the old answer at
 * once, and an answer that comes after another request is ignored.
 */
import { billingErrorMessage } from "$lib/webapp/billingActions.js";
import {
  buildSubscriptionQuotePath,
  unwrap,
  type ApiClient,
  type PostPayload,
} from "$lib/webapp/publicApi.js";
import type { Translate } from "$lib/webapp/types.js";

const QUOTE_DELAY_MS = 90;
/** An answer is usually here sooner; only a later one is worth telling about. */
const LATE_AFTER_MS = 600;

export type CheckoutQuoteBody = PostPayload<"/api/subscription/quote">;

export function createCheckoutQuote(api: () => ApiClient["api"], t: () => Translate) {
  let value = $state<Record<string, unknown> | null>(null);
  let busy = $state(false);
  let late = $state(false);
  let error = $state("");
  let latest = 0;

  async function send(request: number, body: CheckoutQuoteBody): Promise<void> {
    try {
      const response = await api()(buildSubscriptionQuotePath(), {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (request !== latest) return;
      // A rejected quote ({ok:false}) must reach the catch below: its inline error
      // disables Pay instead of showing the client's own estimate as the price.
      value = unwrap(response) as Record<string, unknown>;
      error = "";
    } catch (reason: unknown) {
      if (request !== latest) return;
      value = null;
      error = billingErrorMessage(reason, t(), "wa_checkout_quote_failed");
    } finally {
      if (request === latest) busy = late = false;
    }
  }

  return {
    get value() {
      return value;
    },
    get busy() {
      return busy;
    },
    /** The answer takes long enough for the customer to notice. */
    get late() {
      return busy && late;
    },
    get error() {
      return error;
    },
    /** The choice changed: the next request is on its way. */
    clear(): void {
      value = null;
      error = "";
    },
    /** Nothing to quote. */
    reset(): void {
      value = null;
      error = "";
      busy = false;
    },
    /** Waits with the next quote (a slider is moving) and drops one that is under way. */
    pause(): void {
      latest += 1;
      this.reset();
    },
    idle(): void {
      busy = false;
    },
    /** Asks for a quote after a short pause; returns what cancels it. */
    request(body: CheckoutQuoteBody): () => void {
      const request = ++latest;
      value = null;
      busy = true;
      late = false;
      error = "";
      const timer = window.setTimeout(() => void send(request, body), QUOTE_DELAY_MS);
      const patience = window.setTimeout(() => (late = true), LATE_AFTER_MS);
      return () => {
        window.clearTimeout(timer);
        window.clearTimeout(patience);
      };
    },
  };
}
