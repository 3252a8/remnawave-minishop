import { onMount } from "svelte";
import { SvelteSet } from "svelte/reactivity";
import { unwrap, type ApiClient } from "./publicApi";

export type HomeBannerDismissals = {
  isVisible: (key: string) => boolean;
  dismiss: (key: string) => Promise<void>;
};

export function createHomeBannerDismissals(
  api: () => ApiClient["api"] | undefined
): HomeBannerDismissals {
  const keys = new SvelteSet<string>();
  let ready = $state(false);
  onMount(() => {
    const request = api();
    if (!request) {
      ready = true;
      return;
    }
    const abort = new AbortController();
    void request("/home/banner-dismissals", { signal: abort.signal })
      .then((response) => {
        if (!abort.signal.aborted) {
          for (const key of unwrap(response).dismissed) keys.add(key);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!abort.signal.aborted) ready = true;
      });
    return () => abort.abort();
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
    },
  };
}
