/** The frame of the appearance editors: installed once, by the chunk of the editor that opens. */
import { installInlineStyles } from "$lib/inlineStyles";
import builderStyles from "./builder.css?inline";

export function installBuilderStyles(): void {
  installInlineStyles("builder-styles", builderStyles, "subscription-webapp-admin-css");
}
