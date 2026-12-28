/** The theme editor and its preview: one chunk, loaded when the editor is about to open. */
import { installBuilderStyles } from "../../../builder/builderStyles";

installBuilderStyles();

export { default as ThemeEditor } from "./ThemeEditor.svelte";
export { default as ThemeLookEditor } from "./ThemeLookEditor.svelte";
