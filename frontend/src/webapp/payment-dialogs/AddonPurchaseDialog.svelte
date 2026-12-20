<script lang="ts">
  import type { ComponentProps, Snippet } from "svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { DialogOptionsSkeleton, EmptyCard } from "$components/patterns/webapp/index.js";
  import type { RememberedDialogHeight } from "$lib/webapp/purchaseDialogLoading.svelte.js";
  import { planKey } from "$lib/webapp/tariffs.js";
  import type { PlanView } from "$lib/webapp/types.js";
  import type AddonPurchaseWindow from "../checkout/AddonPurchaseWindow.svelte";
  import {
    activeCheckoutLayout,
    checkoutWindows,
    createCheckoutOpening,
  } from "../checkout/checkoutTemplate.svelte.js";
  import { uniqueKeys } from "../checkout/uniqueKeys.js";

  // A device or traffic top-up: today's dialog, or the same purchase drawn from
  // the blocks of the shop's checkout template.
  let {
    height,
    optionContent,
    ...purchase
  }: ComponentProps<typeof AddonPurchaseWindow> & {
    height?: RememberedDialogHeight;
    /** Classic: what one package row shows. */
    optionContent: Snippet<[PlanView]>;
  } = $props();

  const windows = $derived(checkoutWindows());
  const layout = $derived(purchase.layout === undefined ? activeCheckoutLayout() : purchase.layout);
  const opening = createCheckoutOpening(() => purchase.open);
  // Two packages may come with one key: each keeps a key of its own.
  const keys = $derived(uniqueKeys(purchase.plans, planKey));
</script>

{#if windows && layout && !windows.isClassicCheckoutLayout(layout)}
  <windows.AddonPurchaseWindow
    {...purchase}
    {layout}
    device={purchase.device || windows.currentCheckoutDevice()}
    open={opening.open}
  />
{:else}
  <Dialog
    open={opening.open}
    title={purchase.title}
    description={purchase.description}
    closeLabel={purchase.t("wa_close")}
    onclose={purchase.onclose}
    class={`payment-dialog-card ${purchase.className}`}
    contained={purchase.contained}
  >
    <div
      class="payment-dialog-body"
      style={height?.loadingStyle(purchase.loading)}
      {@attach height?.track(() => purchase.loading)}
    >
      {#if purchase.loading}
        <DialogOptionsSkeleton
          label={purchase.t("wa_tariff_options_loading")}
          rows={3}
          showNote={purchase.skeletonNote}
        />
      {:else if purchase.plans.length}
        {@render purchase.before?.()}
        <div class="option-list">
          {#each purchase.plans as plan, index (keys[index])}
            <button
              class={[
                "option-row plan-row",
                { active: planKey(purchase.selectedPlan) === planKey(plan) },
              ]}
              type="button"
              disabled={purchase.busy}
              onclick={() => purchase.onSelectPlan(plan)}
            >
              {@render optionContent(plan)}
            </button>
          {/each}
        </div>
        {@render purchase.after?.()}
        {@render purchase.controls(null)}
      {:else}
        <EmptyCard>{purchase.emptyText}</EmptyCard>
      {/if}
    </div>
  </Dialog>
{/if}
