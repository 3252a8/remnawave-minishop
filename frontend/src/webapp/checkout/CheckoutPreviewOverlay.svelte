<script lang="ts">
  import type { BuilderPreviewCheckout } from "$lib/webapp/builderPreview.svelte";
  import CheckoutLayoutPreview from "./CheckoutLayoutPreview.svelte";

  // The template editor's draft over the Mini App in its preview frame: the window as
  // the shop would open it, in the theme the app draws. Nothing is requested or paid.
  // It stands beside the shell, so it names the shell's tone itself: the light rules of the
  // windows (their palettes, buttons and inks) hang on `.theme-light`.
  let { checkout, tone = "" }: { checkout: BuilderPreviewCheckout; tone?: string } = $props();
</script>

<div class={["checkout-preview-overlay", tone]} data-scenario={checkout.scenario}>
  <CheckoutLayoutPreview
    layout={checkout.layout}
    scenario={checkout.scenario}
    device={checkout.device}
    language={checkout.language || "ru"}
    tariffs={checkout.tariffs || null}
    description={checkout.description || ""}
  />
</div>

<style>
  .checkout-preview-overlay {
    position: fixed;
    inset: 0;
    z-index: 60;
    display: flex;
  }
  .checkout-preview-overlay > :global(*) {
    flex: 1;
    min-width: 0;
  }
</style>
