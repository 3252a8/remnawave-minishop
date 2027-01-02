<script lang="ts">
  import { onMount, untrack, type ComponentProps } from "svelte";
  import { Users } from "$components/ui/icons.js";
  import { familyState, loadFamily, resetFamily } from "$lib/webapp/family.svelte";
  import { lazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import type { SharedAccessState } from "$lib/webapp/types.js";
  import type FamilyWindow from "./FamilyWindow.svelte";

  // Sharing in the cabinet: reads who has devices of this subscription, meets a person who
  // came by an invitation, and fetches the windows when the first of them opens.
  let {
    loggedIn,
    account = "",
    access = null,
    ...rest
  }: {
    loggedIn: boolean;
    /** The signed-in account: another one must not see the people of the previous. */
    account?: string;
    /** This customer's own access from somebody else. */
    access?: SharedAccessState | null;
  } & ComponentProps<typeof FamilyWindow> = $props();

  const familyWindow = lazyScreen(() => import("./FamilyWindow.svelte"));
  const { api, t } = $derived(rest);

  $effect(() => {
    familyState.shared = access;
  });
  $effect(() => {
    // Counting devices asks the panel, so the home screen does not read this. The devices
    // screen always does: people stay there after the shop stops new invitations.
    if (loggedIn && familyState.visits) void loadFamily(api);
  });
  let asked = "";
  let shownFor = "";
  $effect.pre(() => {
    const now = loggedIn ? account : "";
    if (shownFor && shownFor !== now) resetFamily();
    shownFor = now;
  });
  $effect(() => {
    if (!loggedIn || !account || asked === account || !familyState.token) return;
    asked = account;
    familyState.view = "incoming";
  });
  $effect(() => {
    if (!loggedIn || !familyState.view) return;
    familyWindow.load();
    if (familyState.view === "access" && !untrack(() => familyState.loading)) void loadFamily(api);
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

{#if !loggedIn && familyState.token && familyState.entryIntent}
  <aside class="family-guest">
    <Users size={26} aria-hidden="true" />
    <div>
      <strong>{t("wa_family_incoming")}</strong>
      <p>{t("wa_family_login_hint")}</p>
    </div>
  </aside>
{/if}

{#if loggedIn && familyWindow.component}
  {const Window = $derived(familyWindow.component)}
  <Window {...rest} />
{/if}

<style>
  .family-guest {
    display: flex;
    align-items: center;
    width: min(100% - 32px, 420px);
    margin: 16px auto 0;
    padding: 14px 16px;
    gap: 14px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner, 14px);
    background: var(--panel);
  }
  .family-guest p {
    margin: 2px 0 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
