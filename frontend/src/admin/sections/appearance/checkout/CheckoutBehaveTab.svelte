<script lang="ts">
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import { CHECKOUT_PRESELECTS, type CheckoutPreselect } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    offersPreselect,
    offersSkip,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // "Behaviour": what is chosen from the start and what is skipped. Smoothness, haptics
  // and rolling numbers are the shop's, in its theme.
  let {
    at,
    labels,
    values,
    disabled = false,
    onpatch,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    values: ResolvedCheckout;
    disabled?: boolean;
    onpatch: (patch: CheckoutScreenPatch) => void;
  } = $props();

  const preselects = $derived(offersPreselect(values.scenario));
  const skips = $derived(offersSkip(values));
</script>

{#if preselects || skips}
  <section class="cb-card" data-section="choice">
    <h3>{at("checkout_layout_choice")}</h3>
    <div class="cb-rows">
      {#if preselects}
        <BuilderSettingRow
          label={at("checkout_layout_preselect")}
          hint={values.preselect === "last_paid"
            ? at("checkout_layout_preselect_last_paid_hint")
            : ""}
        >
          <AdminSelect
            controlSize="md"
            value={values.preselect}
            items={CHECKOUT_PRESELECTS.map((value) => ({
              value,
              label: labels.preselects[value],
            }))}
            ariaLabel={at("checkout_layout_preselect")}
            {disabled}
            onValueChange={(value) => onpatch({ preselect: value as CheckoutPreselect })}
          />
        </BuilderSettingRow>
      {/if}
      {#if skips}
        <BuilderSettingRow
          label={at("checkout_layout_skip_single")}
          hint={at("checkout_layout_skip_single_hint")}
          checked={values.skip_single_choice}
          {disabled}
          onchange={(value) => onpatch({ skip_single_choice: value })}
        />
      {/if}
    </div>
  </section>
{/if}
<p class="cb-note" data-section="theme-motion">{at("checkout_layout_behave_theme_note")}</p>
