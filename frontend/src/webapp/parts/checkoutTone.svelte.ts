/**
 * Whether the theme around a checkout window is light or dark: the pictures of
 * the set have a file for each. The shell names its tone with a class.
 */
import type { CheckoutTone } from "$lib/appearance/art/pictures.js";

const SHELL = ".theme-light, .theme-dark";
/** A dialog is drawn at the end of the page, outside the shell whose theme it wears. */
const shellOf = (node: Element) => node.closest(SHELL) ?? document.querySelector(SHELL);

function toneOf(shell: Element | null): CheckoutTone {
  return shell?.classList.contains("theme-light") ? "light" : "dark";
}

export function createCheckoutTone() {
  // A window is made closed, maybe before the page has its theme: until it is opened
  // and follows its own shell, the tone is looked up whenever somebody asks.
  let tone = $state<CheckoutTone | null>(null);
  return {
    get value(): CheckoutTone {
      return (
        tone ?? (typeof document === "undefined" ? "dark" : toneOf(document.querySelector(SHELL)))
      );
    },
    /** Attached to the window: a preview stands in a shell of its own, and a theme may change. */
    follow(node: Element) {
      const shell = shellOf(node);
      tone = toneOf(shell);
      if (!shell || typeof MutationObserver === "undefined") return;
      const observer = new MutationObserver(() => (tone = toneOf(shell)));
      observer.observe(shell, { attributes: true, attributeFilter: ["class"] });
      return () => observer.disconnect();
    },
  };
}
