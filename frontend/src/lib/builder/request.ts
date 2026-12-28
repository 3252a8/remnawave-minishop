/**
 * One-time requests to open an editor of the Appearance section: payment settings
 * lead to the checkout settings that moved into the template editor. Each library
 * reads its own request once, when the section opens.
 */
export type BuilderEditor = "checkout";

const requested = new Set<BuilderEditor>();

export function requestEditor(editor: BuilderEditor): void {
  requested.add(editor);
}

export function takeEditorRequest(editor: BuilderEditor): boolean {
  return requested.delete(editor);
}
