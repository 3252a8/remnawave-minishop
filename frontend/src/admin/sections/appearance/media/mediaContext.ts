/**
 * What an open editor keeps unsaved: the media library's window names it when a picture
 * it shows is deleted (the template editor's draft, which the server does not see yet).
 */
import { createContext } from "svelte";

export type MediaDraft = { key: string; title: string; has: (url: string) => boolean };

const [read, setMediaDraft, has] = createContext<() => MediaDraft | null>();
export { setMediaDraft };

/** Read where it is needed: the draft changes while the window is open. */
export function mediaDraft(): () => MediaDraft | null {
  return has() ? read() : () => null;
}
