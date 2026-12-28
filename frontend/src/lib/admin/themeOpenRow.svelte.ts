/**
 * The open row of «Order» in the theme editor: the preview brings its block into sight and
 * draws an example of one the demo's customer has nothing for (`previewFocus`,
 * lib/webapp/builderPreview.svelte.ts). None while the row has no settings to look at.
 */
export type OpenRow = {
  type: string;
  /** The names of the rows, for the examples. */
  names: Record<string, string>;
};

let row = $state.raw<OpenRow | null>(null);

export function openRow(): OpenRow | null {
  return row;
}

/** `key` — the open row of the list; none without settings (`off`). */
export function showOpenRow(
  items: readonly { key: string; name: string }[] = [],
  key: string | null = null,
  off: (key: string) => boolean = () => false
): void {
  const open = key !== null && items.some((item) => item.key === key) && !off(key);
  if (open) row = { type: key, names: Object.fromEntries(items.map((i) => [i.key, i.name])) };
  else if (row) row = null;
}
