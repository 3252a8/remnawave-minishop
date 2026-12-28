/**
 * What an open editor keeps unsaved: the media library's window names it when a picture
 * it shows is deleted (the template editor's draft, which the server does not see yet).
 */
import { getContext, setContext } from "svelte";

export type MediaDraft = { key: string; title: string; has: (url: string) => boolean };

const KEY = Symbol("media-draft");

export function setMediaDraft(draft: () => MediaDraft | null): void {
  setContext(KEY, draft);
}

/** Read where it is needed: the draft changes while the window is open. */
export function mediaDraft(): () => MediaDraft | null {
  return getContext<(() => MediaDraft | null) | undefined>(KEY) ?? (() => null);
}
