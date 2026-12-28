<script lang="ts">
  import { Fingerprint, Mail, Plus } from "$components/ui/icons.js";
  import ProviderLogo from "../auth/ProviderLogo.svelte";

  // A way to sign in as a round mark: linked as it is, one still to link in a dashed ring
  // with a plus. The words stand beside it or in its `label`.
  let {
    id,
    size = 42,
    linked = true,
    label = "",
  }: { id: string; size?: number; linked?: boolean; label?: string } = $props();
  const inner = $derived(Math.round(size * 0.48));
</script>

<span
  class="settings-way"
  data-way={id}
  data-linked={linked ? "" : undefined}
  style:--way={`${size}px`}
  role={label ? "img" : undefined}
  aria-label={label || undefined}
  aria-hidden={label ? undefined : "true"}
>
  {#if id === "telegram"}<ProviderLogo provider={id} {size} />
  {:else if id === "email"}<Mail size={inner} />
  {:else if id === "passkey"}<Fingerprint size={inner} />
  {:else}<ProviderLogo provider={id} size={inner} />{/if}
  {#if !linked}<i><Plus size={size > 34 ? 11 : 9} strokeWidth={3.4} /></i>{/if}
</span>
