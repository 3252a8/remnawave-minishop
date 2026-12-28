/**
 * The styles of the templated windows. They travel inside the windows' own
 * chunk, so a shop without a template never downloads them and the code never
 * arrives without its look.
 */
import { installInlineStyles } from "$lib/inlineStyles.js";
import base from "./checkout.css?inline";
import frame from "./checkout-frame.css?inline";
import tariffs from "./checkout-tariffs.css?inline";
import poster from "./checkout-poster.css?inline";
import stage from "./checkout-stage.css?inline";
import surface from "./checkout-surface.css?inline";
import screens from "./checkout-screens.css?inline";
import large from "./checkout-large.css?inline";
import termBar from "../parts/term-bar.css?inline";

/** Adds the styles once for the page, the admin bundle's preview included. */
export function installCheckoutStyles(): void {
  installInlineStyles(
    "checkout-template-styles",
    [base, frame, tariffs, termBar, poster, stage, surface, screens, large].join("\n")
  );
}
