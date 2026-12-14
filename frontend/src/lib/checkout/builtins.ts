/**
 * The built-in checkout templates for clients without a server (docs demo,
 * mock API, admin preview). The data is generated from the backend's
 * resolved built-ins by `scripts/export_checkout_builtins.py`, so the demo
 * serves exactly what the server would; never edit the JSON by hand.
 */
import data from "./builtinLayouts.generated.json";
import type { CheckoutLayout } from "./layout.js";
import { normalizeCheckoutLayout } from "./resolve.js";

export const BUILTIN_CHECKOUT_LAYOUT_KEYS = [
  "classic",
  "steps",
  "compact",
  "showcase",
  "poster",
  "prism",
] as const;
export type BuiltinCheckoutLayoutKey = (typeof BUILTIN_CHECKOUT_LAYOUT_KEYS)[number];

const BUILTINS = data as Record<string, unknown>;

/** A fresh copy of a built-in (resolved like the server does), or null. */
export function builtinCheckoutLayout(key: string): CheckoutLayout | null {
  if (!Object.hasOwn(BUILTINS, key)) return null;
  const layout = normalizeCheckoutLayout(JSON.parse(JSON.stringify(BUILTINS[key])));
  return layout
    ? { ...layout, based_on: (BUILTINS[key] as { based_on?: null }).based_on ?? null }
    : null;
}
