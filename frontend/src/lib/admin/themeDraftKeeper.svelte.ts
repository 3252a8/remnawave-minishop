/**
 * The draft of the theme editor on the server: written a moment after a change, dropped
 * when the change is undone, and never written after the theme itself was saved. The
 * editor says "the draft stays on the server" only while that is so (`failed`).
 */
import type { ThemeBuilder } from "$lib/theme/builder";
import type { AdminApi } from "./checkoutLayoutsApi";
import { discardBuilderDraft, saveBuilderDraft, themeBuilderErrorCode } from "./themeBuilderApi";

export type DraftParts = { builder: ThemeBuilder; css: string; migrated: string };

export function createDraftKeeper(api: AdminApi, { delay = 1200, retry = 10_000 } = {}) {
  let failed = $state(false);
  let key = "";
  /** What the server has to be brought to: the parts to write, or `null` for no draft. */
  let wanted: DraftParts | null | undefined;
  /** The server holds a draft of the theme. */
  let kept = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let running: Promise<void> = Promise.resolve();
  let closed = false;

  async function send() {
    const parts = wanted;
    wanted = undefined;
    if (parts === undefined || !key || (parts === null && !kept)) return;
    const theme = key;
    try {
      if (parts) await saveBuilderDraft(api, theme, parts.builder, parts.css, parts.migrated);
      else await discardBuilderDraft(api, theme);
      if (theme !== key) return;
      kept = Boolean(parts);
      failed = false;
    } catch (cause) {
      if (theme !== key) return;
      failed = Boolean(parts);
      // Another change meanwhile is on its way already, and a refusal would be the same again.
      if (closed || wanted !== undefined || themeBuilderErrorCode(cause)) return;
      wanted = parts;
      timer = setTimeout(() => void flush(), retry);
    }
  }
  /** Sends what waits now; one request at a time, in the order of the changes. */
  function flush(): Promise<void> {
    clearTimeout(timer);
    running = running.then(send);
    return running;
  }

  return {
    /** The last change could not be written: leaving the editor would lose it. */
    get failed() {
      return failed;
    },
    /** A theme was opened, with or without a draft on the server. */
    opened(theme: string, hasDraft: boolean) {
      clearTimeout(timer);
      key = theme;
      kept = hasDraft;
      wanted = undefined;
      failed = false;
    },
    /** The parts changed; `null` when nothing differs from the saved theme any more. */
    changed(parts: DraftParts | null) {
      clearTimeout(timer);
      wanted = parts;
      if (!parts) failed = false;
      timer = setTimeout(() => void flush(), delay);
    },
    flush,
    /** Before the theme is saved or rolled back: nothing is written behind it. */
    async hold() {
      clearTimeout(timer);
      wanted = undefined;
      await running;
      clearTimeout(timer);
      wanted = undefined;
    },
    /** The editor is left: what waits is sent once. */
    close() {
      closed = true;
      void flush();
    },
  };
}
