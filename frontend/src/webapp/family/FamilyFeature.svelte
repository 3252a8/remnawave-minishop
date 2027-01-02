<script lang="ts">
  import { onMount, untrack, type ComponentProps } from "svelte";
  import { familyState, loadFamily, resetFamily } from "$lib/webapp/family.svelte";
  import { lazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import type { SharedAccessState } from "$lib/webapp/types.js";
  import type FamilyWindow from "./FamilyWindow.svelte";

  // Sharing in the cabinet: reads who has devices of this subscription, and fetches the
  // windows when the first of them opens. The people are on a screen of their own.
  let {
    loggedIn,
    account = "",
    access = null,
    term = "",
    ...rest
  }: {
    loggedIn: boolean;
    /** The signed-in account: another one must not see the people of the previous. */
    account?: string;
    /** This customer's own access from somebody else. */
    access?: SharedAccessState | null;
    /** What the customer's own subscription is now: a new tariff changes the people's part. */
    term?: string;
  } & ComponentProps<typeof FamilyWindow> = $props();

  const familyWindow = lazyScreen(() => import("./FamilyWindow.svelte"));
  const { api } = $derived(rest);

  $effect(() => {
    familyState.shared = access;
  });
  $effect(() => {
    // Counting devices asks the panel, so the home screen does not read this. The screens of
    // devices and of sharing do: people stay after the shop stops new invitations.
    if (loggedIn && familyState.visits) void loadFamily(api);
  });
  let termRead = "";
  $effect(() => {
    const now = term;
    untrack(() => {
      if (loggedIn && familyState.loaded && termRead && termRead !== now) void loadFamily(api);
    });
    termRead = now;
  });
  let shownFor = "";
  $effect.pre(() => {
    const now = loggedIn ? account : "";
    if (shownFor && shownFor !== now) resetFamily();
    shownFor = now;
  });
  $effect(() => {
    if (loggedIn && familyState.view) familyWindow.load();
  });
  onMount(() => {
    // The other side may have accepted or left while the cabinet was in the background.
    const refresh = () => {
      if (loggedIn && familyState.loaded) void loadFamily(api);
    };
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  });
</script>

{#if loggedIn && familyWindow.component}
  {const Window = $derived(familyWindow.component)}
  <Window {...rest} />
{/if}
