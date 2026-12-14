<script lang="ts">
  import { CLASSIC_METHOD_VIEWS } from "$lib/admin/checkoutLayoutEditor";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutSegmented from "./CheckoutSegmented.svelte";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // Classic keeps its own markup, so its purchase holds only what that markup can
  // change, under the names the other templates use for it. The values are store
  // settings: the paid trial and payment links open in classic whatever template is
  // active.
  let {
    at,
    labels,
    store,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    store: CheckoutStoreSettings;
  } = $props();

  type MethodView = keyof typeof CLASSIC_METHOD_VIEWS;
  const locked = $derived(!store.ready || store.saving);
  const methodItems = $derived(
    (Object.keys(CLASSIC_METHOD_VIEWS) as MethodView[]).map((view) => ({
      value: view,
      label: labels.views.methods[view],
    }))
  );
</script>

<section class="cb-card cb-rows" data-section="classic">
  <CheckoutSettingRow label={labels.blocks.methods}>
    <CheckoutSegmented
      label={labels.blocks.methods}
      labelHidden
      value={store.methodsMode === "buttons" ? "grid" : "select"}
      items={methodItems}
      disabled={locked}
      onchange={(view) => store.setMethodsMode(CLASSIC_METHOD_VIEWS[view as MethodView])}
    />
  </CheckoutSettingRow>
  <CheckoutSettingRow
    label={at("checkout_layout_addons_expanded")}
    hint={at("checkout_layout_addons_expanded_hint")}
    checked={store.addonsExpanded}
    disabled={locked}
    onchange={(value) => store.setAddonsExpanded(value)}
  />
  <CheckoutSettingRow
    label={at("checkout_layout_animate_values")}
    hint={at("checkout_layout_animate_values_hint")}
    checked={store.valueAnimation}
    disabled={locked}
    onchange={(value) => store.setValueAnimation(value)}
  />
</section>
