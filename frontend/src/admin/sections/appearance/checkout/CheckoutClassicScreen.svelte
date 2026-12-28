<script lang="ts">
  import { CLASSIC_METHOD_VIEWS } from "$lib/admin/checkoutLayoutEditor";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // What classic's own markup can change, under the names the other templates use
  // for it. The values are store settings, saved in classic itself: the paid trial and
  // payment links open in classic whatever template is active. Everything else of
  // classic is changed in the tabs below and saved as a template of the shop's own.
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

<section class="cb-card" data-section="classic">
  <h3>{at("checkout_layout_classic_store_title")}</h3>
  <div class="cb-card-body cb-classic-note">
    <p class="cb-note">{at("checkout_layout_classic_screen_note_base")}</p>
  </div>
  <div class="cb-rows">
    <BuilderSettingRow settingKey={store.keys.methods} label={labels.blocks.methods}>
      <BuilderSegmented
        label={labels.blocks.methods}
        labelHidden
        value={store.methodsMode === "buttons" ? "grid" : "select"}
        items={methodItems}
        disabled={locked}
        onchange={(view) => store.setMethodsMode(CLASSIC_METHOD_VIEWS[view as MethodView])}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      settingKey={store.keys.sliders}
      label={at("checkout_layout_addons_expanded")}
      hint={at("checkout_layout_addons_expanded_hint")}
      checked={store.addonsExpanded}
      disabled={locked}
      onchange={(value) => store.setAddonsExpanded(value)}
    />
    <BuilderSettingRow
      settingKey={store.keys.animation}
      label={at("checkout_layout_animate_values")}
      hint={at("checkout_layout_animate_values_hint")}
      checked={store.valueAnimation}
      disabled={locked}
      onchange={(value) => store.setValueAnimation(value)}
    />
  </div>
</section>

<style>
  /* The words under the heading: the rows below keep their line. */
  .cb-classic-note {
    border-bottom: 1px solid var(--admin-border);
  }
  .cb-classic-note > :global(.cb-note) {
    margin-top: 0;
  }
</style>
