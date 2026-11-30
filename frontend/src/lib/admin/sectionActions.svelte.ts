/**
 * Page-header actions for sections whose dialogs live in the section itself
 * (gifts, plugins, partners, tariffs). The header asks; the mounted section
 * answers once and clears the request.
 */
export type SectionActionRequest = { section: string; action: string; id: number };

let current = $state<SectionActionRequest | null>(null);
let nextId = 0;

type SectionCreateAction = { section: string; label: string; run: () => void };
let createAction = $state.raw<SectionCreateAction | null>(null);

/** Inline editors expose their create action only while showing their list. */
export function registerSectionCreate(section: string, label: string, run: () => void): () => void {
  const action = { section, label, run };
  createAction = action;
  return () => {
    if (createAction === action) createAction = null;
  };
}

export function getSectionCreate(section: string): SectionCreateAction | null {
  return createAction?.section === section ? createAction : null;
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
