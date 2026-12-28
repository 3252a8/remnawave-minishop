<script lang="ts">
  import type { ServerStatusStore } from "$lib/webapp/stores/serverStatusStore.svelte";
  import type { OpenLinkAction, Translate, VoidAction } from "$lib/webapp/types.js";
  import UserExtensionPoint from "../extensions/UserExtensionPoint.svelte";
  import ServerStatusCard from "../ServerStatusCard.svelte";

  // The status of the servers on the home screen, when the shop shows it there.
  let {
    serverStatusShowOnHome,
    statusStore,
    goStatus,
    openExternalLink,
    t,
  }: {
    serverStatusShowOnHome: boolean;
    statusStore: ServerStatusStore;
    goStatus: VoidAction;
    openExternalLink: OpenLinkAction;
    t: Translate;
  } = $props();
</script>

{#if serverStatusShowOnHome}
  <UserExtensionPoint target="user.home.status">
    <ServerStatusCard {statusStore} {goStatus} {openExternalLink} {t} />
  </UserExtensionPoint>
{/if}
