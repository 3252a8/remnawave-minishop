<script lang="ts">
  import { Fingerprint, Mail } from "$components/ui/icons.js";
  import type { LoginMethodId } from "$lib/admin/settingsLogin";
  import ProviderLogo from "../../../webapp/auth/ProviderLogo.svelte";

  // The mark of a way to sign in, the one its button has on the sign-in screen.
  let { id, size }: { id: LoginMethodId; size: number } = $props();
</script>

{#if id === "email"}<Mail {size} aria-hidden="true" />{:else if id === "passkey"}<Fingerprint
    {size}
    aria-hidden="true"
  />{:else}<ProviderLogo provider={id} {size} />{/if}
