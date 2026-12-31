import type { Snippet } from "svelte";

/**
 * Page-header actions for sections whose dialogs live in the section itself
 * (gifts, plugins, partners, tariffs). The header asks; the mounted section
 * answers once and clears the request.
 */
export type SectionActionRequest = { section: string; action: string; id: number };

let current = $state<SectionActionRequest | null>(null);
let nextId = 0;

type SectionCreateAction = {
  section: string;
  label: string;
  phoneLabel?: string;
  run: () => void;
};
let createAction = $state.raw<SectionCreateAction | null>(null);

/**
 * Inline editors expose their create action only while showing their list.
 * On phones the header button shrinks to a bare plus; a page that holds more
 * than one kind of thing passes `phoneLabel` (a short noun) to keep it clear.
 */
export function registerSectionCreate(
  section: string,
  label: string,
  run: () => void,
  phoneLabel?: string
): () => void {
  const action = { section, label, phoneLabel, run };
  createAction = action;
  return () => {
    if (createAction === action) createAction = null;
  };
}

export function getSectionCreate(section: string): SectionCreateAction | null {
  return createAction?.section === section ? createAction : null;
}

let headerChanges = $state.raw<{ section: string; changes: Snippet } | null>(null);

/**
 * A section whose changes gather over several screens shows their list in the page header,
 * beside the Save. The snippet is drawn there, outside the section: it takes no context of it.
 */
export function registerHeaderChanges(section: string, changes: Snippet): () => void {
  const slot = { section, changes };
  headerChanges = slot;
  return () => {
    if (headerChanges === slot) headerChanges = null;
  };
}

export function getHeaderChanges(section: string): Snippet | undefined {
  return headerChanges?.section === section ? headerChanges.changes : undefined;
}

export function requestSectionAction(section: string, action: string): void {
  nextId += 1;
  current = { section, action, id: nextId };
}

/** Returns true once for a matching request; read it inside an `$effect`. */
export function takeSectionAction(section: string, action: string): boolean {
  const request = current;
  if (!request || request.section !== section || request.action !== action) return false;
  current = null;
  return true;
}
