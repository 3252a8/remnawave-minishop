<script lang="ts">
  import Spinner from "$components/ui/spinner.svelte";
  import { checkoutIsWaiting } from "./checkoutTemplate.svelte.js";

  // Between a press of "buy" and the first frame of a templated window its code may
  // still be on the way. A short wait stays unseen; a longer one dims the page as
  // the window will, so nobody presses again.
  let { label }: { label: string } = $props();
</script>

{#if checkoutIsWaiting()}
  <div class="checkout-waiting" role="status" aria-label={label}><Spinner size="lg" /></div>
{/if}

<style>
  .checkout-waiting {
    position: fixed;
    inset: 0;
    z-index: 220;
    display: grid;
    place-items: center;
    background: var(--overlay-scrim);
    --co-waiting-ink: #fff;
    color: var(--co-waiting-ink);
    animation: checkout-waiting 160ms ease 250ms backwards;
  }

  @keyframes checkout-waiting {
    from {
      opacity: 0;
    }
  }
</style>
