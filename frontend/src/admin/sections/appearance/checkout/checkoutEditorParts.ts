/** The template editor and its live preview: one chunk, loaded when either is about to open. */
import { installBuilderStyles } from "../../../builder/builderStyles";

installBuilderStyles();

export { default as CheckoutLayoutEditor } from "./CheckoutLayoutEditor.svelte";
export { default as CheckoutPreviewPane } from "./CheckoutPreviewPane.svelte";
