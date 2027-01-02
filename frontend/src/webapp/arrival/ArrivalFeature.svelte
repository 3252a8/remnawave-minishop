<script lang="ts">
  import { untrack } from "svelte";
  import { arrivalState, leaveArrival, loadArrival, nextArrival } from "$lib/webapp/arrival.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";

  // Asks the shop about the link a person came by, before and after signing in: whether the
  // account can take it is known only then.
  let {
    api,
    ready,
    account = "",
    language,
  }: {
    api: ApiClient["api"];
    /** It is known who is here, and nothing else has the page now. */
    ready: boolean;
    /** The signed-in account, empty for a guest. */
    account?: string;
    language: string;
  } = $props();

  let seenBy: string | null = null;
  let requested = "";
  $effect(() => {
    const now = account;
    if (!ready) return;
    untrack(() => {
      // What was said to a guest or to another account is not repeated to this one.
      const { accepted, problem } = arrivalState;
      if (seenBy !== null && seenBy !== now && (accepted || problem?.dead)) leaveArrival();
    });
    seenBy = now;
  });
  $effect(() => {
    const next = nextArrival();
    // The page that tells that it is done, or why not, stays until the person leaves it.
    if (!ready || !next || arrivalState.accepted || arrivalState.problem?.dead) return;
    // Once for an account and for every opening by hand: a shop that fails is not asked in a loop.
    const key = [account, arrivalState.openings, next.kind, next.token].join(":");
    if (requested === key) return;
    requested = key;
    untrack(() => void loadArrival(api, next, language));
  });
</script>
