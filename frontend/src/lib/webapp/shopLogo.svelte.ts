/**
 * The shop's logo changed while the Mini App is open: the page took its address when it
 * started. The admin panel is a bundle of its own and says so by an event of the window;
 * the theme editor's preview hears it from the editor (`builderPreview.svelte.ts`).
 */
const SHOP_LOGO_EVENT = "minishop:shop-logo";

/** The logo to draw instead of the one the page started with; empty for that one. */
export const shopLogo = $state({ url: "" });

/**
 * A file of the shop, or the demo's upload. An address elsewhere stays as the server gives
 * it: the cabinet takes such a logo through the shop.
 */
export function ownLogo(url: unknown): string {
  const value = typeof url === "string" ? url.trim() : "";
  return /^\/(?!\/)/.test(value) || value.startsWith("data:image/") ? value : "";
}

export function announceShopLogo(url: string): void {
  window.dispatchEvent(new CustomEvent(SHOP_LOGO_EVENT, { detail: url }));
}

export function followShopLogo(): () => void {
  const listen = (event: Event) => {
    shopLogo.url = ownLogo((event as CustomEvent<unknown>).detail);
  };
  window.addEventListener(SHOP_LOGO_EVENT, listen);
  return () => window.removeEventListener(SHOP_LOGO_EVENT, listen);
}
