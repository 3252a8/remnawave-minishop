import { SvelteMap } from "svelte/reactivity";
import { buildDocumentApiPath } from "../informationPages.js";
import { SUPPORT_HELP_CHANGED_EVENT } from "../supportHelpEvent.js";
import { unwrap, type ApiClient, type PostPayload } from "../publicApi.js";
import { supportHelpFromPayload, type SupportHelp } from "../supportHelp.js";

export type HelpArticleBody = { markdown: string } | { failed: true };

/** The help and the articles read in this session; both are asked for once. */
export function createSupportHelpStore(api: ApiClient["api"]) {
  let help = $state.raw<SupportHelp | null>(null);
  const bodies = new SvelteMap<string, HelpArticleBody>();
  const bodyRequests = new Map<string, Promise<void>>();
  let loaded = false;
  let inFlight: Promise<void> | null = null;
  let revision = $state(0);

  if (typeof window !== "undefined") {
    window.addEventListener(SUPPORT_HELP_CHANGED_EVENT, () => {
      // The read help stays on the screen until its next visitor has the new one.
      loaded = false;
      inFlight = null;
      bodyRequests.clear();
      bodies.clear();
      revision += 1;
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
    const pending = bodyRequests.get(slug);
    if (pending) return pending;
    const request = Promise.resolve()
      .then(() => api(buildDocumentApiPath(slug)))
      .then((response) => {
        if (bodyRequests.get(slug) !== request) return;
        bodies.set(slug, { markdown: unwrap(response).markdown });
      })
      .catch(() => {
        if (bodyRequests.get(slug) === request) bodies.set(slug, { failed: true });
      })
      .finally(() => {
        if (bodyRequests.get(slug) === request) bodyRequests.delete(slug);
      });
    bodyRequests.set(slug, request);
    return request;
  }

  /** The customer is thanked at once; a lost answer is no reason to bother them. */
  async function markHelped(slug: string): Promise<void> {
    try {
      const payload = { slug } satisfies PostPayload<"/api/support/help/helped">;
      // In the background: maintenance or an ended session must not replace the thanks.
      await api<"/support/help/helped", { method: "POST"; body: string; background: true }>(
        "/support/help/helped",
        { method: "POST", body: JSON.stringify(payload), background: true }
      );
    } catch {
      // Nothing to tell the customer.
    }
  }

  return {
    /** `null` until the first answer. */
    get help() {
      return help;
    },
    /** Grows when the owner changes the help here: what the shop said at start is outdated. */
    get revision() {
      return revision;
    },
    articleBody: (slug: string) => bodies.get(slug),
    load,
    loadArticle,
    markHelped,
  };
}

export type SupportHelpStore = ReturnType<typeof createSupportHelpStore>;
