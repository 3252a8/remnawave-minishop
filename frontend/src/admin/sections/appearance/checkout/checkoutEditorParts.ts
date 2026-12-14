/** The template editor and its live preview: one chunk, loaded when either is about to open. */
import { installInlineStyles } from "$lib/inlineStyles";
import editorStyles from "./CheckoutEditor.css?inline";

installInlineStyles("checkout-editor-styles", editorStyles, "subscription-webapp-admin-css");

export { default as CheckoutLayoutEditor } from "./CheckoutLayoutEditor.svelte";
export { default as CheckoutPreviewPane } from "./CheckoutPreviewPane.svelte";
