import { SvelteMap } from "svelte/reactivity";
import { buildDocumentApiPath } from "../informationPages.js";
import { SUPPORT_HELP_CHANGED_EVENT } from "../supportHelpEvent.js";
import { unwrap, type ApiClient } from "../publicApi.js";
import { supportHelpFromPayload, type SupportHelp } from "../supportHelp.js";

export type HelpArticleBody = { markdown: string } | { failed: true };

/** The help and the articles read in this session; both are asked for once. */
export function createSupportHelpStore(api: ApiClient["api"]) {
  let help = $state.raw<SupportHelp | null>(null);
  const bodies = new SvelteMap<string, HelpArticleBody>();
  const bodyRequests = new Map<string, Promise<void>>();
  let loaded = false;
  let inFlight: Promise<void> | null = null;
  let changed = $state(false);

  if (typeof window !== "undefined") {
    window.addEventListener(SUPPORT_HELP_CHANGED_EVENT, () => {
      changed = true;
      loaded = false;
      inFlight = null;
      help = null;
      bodies.clear();
    });
  }

  function load(): Promise<void> {
    if (inFlight) return inFlight;
    if (loaded) return Promise.resolve();
    const request = Promise.resolve()
      .then(() => api("/support/help"))
      .then((response) => {
        if (inFlight !== request) return;
        help = supportHelpFromPayload(unwrap(response));
        loaded = true;
      })
      .catch(() => {
        // Support works without the help; the next visit asks again.
        if (inFlight === request) help = { topics: [], articles: [] };
      })
      .finally(() => {
        if (inFlight === request) inFlight = null;
      });
    inFlight = request;
    return request;
  }

  function loadArticle(slug: string): Promise<void> {
    const body = bodies.get(slug);
    if (body && !("failed" in body)) return Promise.resolve();
    let request = bodyRequests.get(slug);
    if (!request) {
      request = Promise.resolve()
        .then(() => api(buildDocumentApiPath(slug)))
        .then((response) => {
          bodies.set(slug, { markdown: unwrap(response).markdown });
        })
        .catch(() => {
          bodies.set(slug, { failed: true });
        })
        .finally(() => {
          bodyRequests.delete(slug);
        });
      bodyRequests.set(slug, request);
    }
    return request;
  }

  return {
    /** `null` until the first answer. */
    get help() {
      return help;
    },
    /** The owner has just changed the help here, so what the shop said at start is outdated. */
    get changed() {
      return changed;
    },
    articleBody: (slug: string) => bodies.get(slug),
    load,
    loadArticle,
  };
}

export type SupportHelpStore = ReturnType<typeof createSupportHelpStore>;
