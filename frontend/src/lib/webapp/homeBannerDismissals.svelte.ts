import { onMount } from "svelte";
import { SvelteSet } from "svelte/reactivity";
import { homeFeed } from "./homeFeedCache";
import { unwrap, type ApiClient } from "./publicApi";

export type HomeBannerDismissals = {
  isVisible: (key: string) => boolean;
  dismiss: (key: string) => Promise<void>;
};

const DISMISSALS_RETRY_BASE_MS = 2_000;
const DISMISSALS_RETRY_MAX_MS = 60_000;

/** Pause before the next attempt to read the saved dismissals: 2 s, doubling, up to a minute. */
export function dismissalsRetryDelay(attempt: number): number {
  return Math.min(DISMISSALS_RETRY_MAX_MS, DISMISSALS_RETRY_BASE_MS * 2 ** attempt);
}

/**
 * Read the saved dismissals, retrying until they arrive. `onLoaded` runs only after a
 * successful read, so a failed request never makes dismissed banners come back.
 * Returns a function that stops loading.
 */
export function loadHomeBannerDismissals(
  request: ApiClient["api"],
  onLoaded: (dismissed: string[]) => void
): () => void {
  const abort = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let attempt = 0;
  const load = () => {
    request("/home/banner-dismissals", { signal: abort.signal })
      .then((response) => {
        if (!abort.signal.aborted) onLoaded(unwrap(response).dismissed);
      })
      .catch(() => {
        if (!abort.signal.aborted) timer = setTimeout(load, dismissalsRetryDelay(attempt++));
      });
  };
  load();
  return () => {
    abort.abort();
    clearTimeout(timer);
  };
}

export function createHomeBannerDismissals(
  api: () => ApiClient["api"] | undefined,
  account = ""
): HomeBannerDismissals {
  // The dismissals known from an earlier visit apply at once (homeFeedCache.ts)
  // and are refreshed below; without them dismissible banners stay hidden until
  // the saved dismissals are known.
  const feed = homeFeed(account);
  const keys = new SvelteSet<string>(feed.dismissed ?? []);
  let ready = $state(feed.dismissed !== undefined);
  onMount(() => {
    const request = api();
    if (!request) {
      ready = true;
      return;
    }
    return loadHomeBannerDismissals(request, (dismissed) => {
      for (const key of dismissed) keys.add(key);
      feed.dismissed = [...keys];
      ready = true;
    });
  });
  return {
    isVisible: (key) => ready && !keys.has(key),
    async dismiss(key) {
      const request = api();
      if (request)
        unwrap(
          await request("/home/banner-dismissals", {
            method: "POST",
            body: JSON.stringify({ banner_key: key }),
          })
        );
      keys.add(key);
      if (feed.dismissed) feed.dismissed = [...keys];
    },
  };
}
