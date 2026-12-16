/**
 * A built-in checkout template is changed like any other, and what is saved of it
 * becomes a template of the shop's own: built-ins are never changed. This keeps what
 * the editor knows of that template once it is made, and what the shop shows since.
 */
import {
  activateCheckoutLayout,
  saveAsOwnCheckoutLayout,
  type AdminApi,
  type CheckoutLayoutItem,
} from "./checkoutLayoutsApi";
import type { CheckoutLayout, LocalizedText } from "$lib/checkout/layout";

export type OwnResult =
  /** The built-in was in the shop: the new template took its place. */
  | { kind: "active" }
  /** Another template is in the shop, and stays. */
  | { kind: "kept"; shown: string }
  /** The shop shows the built-in again. */
  | { kind: "restored" }
  /** The owner put it in the shop afterwards. */
  | { kind: "activated" }
  /** It should have taken the built-in's place, but the shop did not switch. */
  | { kind: "unactivated" };

type Options = {
  api: () => AdminApi;
  /** The template the shop shows. */
  active: () => string;
  /** The name of a template in the library, by its key. */
  nameOf: (key: string) => string;
  /** The shop shows another template now: `null` is classic. */
  onactive: (key: string | null) => void;
};

export function createOwnVersion({ api, active, nameOf, onactive }: Options) {
  let madeFrom = $state.raw<CheckoutLayoutItem | null>(null);
  let result = $state.raw<OwnResult | null>(null);

  /** Where the new template is: in the built-in's place if that one was in the shop. */
  async function place(source: CheckoutLayoutItem, saved: CheckoutLayoutItem): Promise<OwnResult> {
    const shown = active();
    if (shown !== source.key) return { kind: "kept", shown: nameOf(shown) };
    try {
      onactive(await activateCheckoutLayout(api(), saved.key));
      return { kind: "active" };
    } catch {
      return { kind: "unactivated" };
    }
  }

  return {
    get madeFrom() {
      return madeFrom;
    },
    get result() {
      return result;
    },
    reset() {
      madeFrom = null;
      result = null;
    },
    /** Saves the changes of `source` as a new template; `onmade` runs before it is placed. */
    async make(
      source: CheckoutLayoutItem,
      layout: CheckoutLayout,
      name: LocalizedText,
      onmade: (saved: CheckoutLayoutItem) => void
    ): Promise<void> {
      const saved = await saveAsOwnCheckoutLayout(api(), source.key, layout, name);
      madeFrom = source;
      onmade(saved);
      result = await place(source, saved);
    },
    /** The shop shows `key` now; a refusal is thrown to the caller. */
    async show(key: string, next: OwnResult): Promise<void> {
      onactive(await activateCheckoutLayout(api(), key === "classic" ? null : key));
      result = next;
    },
  };
}
