<script lang="ts">
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import {
    CHECKOUT_HAPTICS,
    CHECKOUT_PRESELECTS,
    type CheckoutHaptics,
    type CheckoutMotion,
    type CheckoutPreselect,
  } from "$lib/checkout/layout";
  import { createCheckoutHaptics } from "$lib/checkout/haptics";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    offersPreselect,
    offersSkip,
    offersValueAnimation,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutSettingRow from "./CheckoutSettingRow.svelte";
  import CheckoutStepSlider from "./CheckoutStepSlider.svelte";
  import { options, type CheckoutLabels } from "./checkoutLabels";

  // "Behaviour": what is chosen from the start, how things move and how a phone
  // answers a touch.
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
  let level: CheckoutHaptics = "off";
  const haptics = createCheckoutHaptics(() => level);
  let settled: ReturnType<typeof setTimeout> | undefined;

  // In Telegram the owner's own phone answers with the chosen strength, once the
  // slider rests: a finger that only scrolls the page moves it there and back.
  function setHaptics(value: string) {
    const before = values.haptics;
    onpatch({ haptics: value as CheckoutHaptics });
    if (settled === undefined) level = before;
    else clearTimeout(settled);
    settled = setTimeout(() => {
      settled = undefined;
      if (values.haptics === level) return;
      level = values.haptics;
      haptics.impact();
    }, 180);
  }
  $effect(() => () => clearTimeout(settled));
</script>

{#if preselects || skips}
  <section class="cb-card" data-section="choice">
    <h3>{at("checkout_layout_choice")}</h3>
    <div class="cb-rows">
      {#if preselects}
        <CheckoutSettingRow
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
        </CheckoutSettingRow>
      {/if}
      {#if skips}
        <CheckoutSettingRow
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
<section class="cb-card" data-section="motion">
  <h3>{at("checkout_layout_motion_title")}</h3>
  <div class="cb-rows">
    <CheckoutSettingRow label={at("checkout_layout_motion")}>
      <CheckoutStepSlider
        label={at("checkout_layout_motion")}
        value={values.motion}
        items={options(labels.motions)}
        {disabled}
        onchange={(value) => onpatch({ motion: value as CheckoutMotion })}
      />
    </CheckoutSettingRow>
    {#if offersValueAnimation(values) && values.motion !== "none"}
      <CheckoutSettingRow
        label={at("checkout_layout_animate_values")}
        hint={at("checkout_layout_animate_values_hint")}
        checked={values.animate_values}
        {disabled}
        onchange={(value) => onpatch({ animate_values: value })}
      />
    {/if}
  </div>
</section>
<section class="cb-card" data-section="haptics">
  <h3>{at("checkout_layout_haptics")}</h3>
  <div class="cb-rows">
    <CheckoutSettingRow
      label={at("checkout_layout_haptics_level")}
      hint={at("checkout_layout_haptics_hint")}
    >
      <CheckoutStepSlider
        label={at("checkout_layout_haptics")}
        value={values.haptics}
        items={CHECKOUT_HAPTICS.map((value) => ({ value, label: labels.haptics[value] }))}
        {disabled}
        onchange={setHaptics}
      />
    </CheckoutSettingRow>
  </div>
</section>
