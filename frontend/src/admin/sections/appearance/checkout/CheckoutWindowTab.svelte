<script lang="ts">
  import {
    CHECKOUT_TEXT_SIZES,
    CHECKOUT_WINDOWS,
    type CheckoutDesktopWindow,
    type CheckoutTextSize,
    type CheckoutWindow,
  } from "$lib/checkout/layout";
  import type { ResolvedCheckout } from "$lib/checkout/resolve";
  import {
    desktopWindow,
    isPictured,
    offersPriceSize,
    screenDesktopWindows,
    screenFlows,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import { windowDrawing } from "./checkoutDrawings";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import type { CheckoutLabels } from "./checkoutLabels";

  // "Window": how a screen opens on a phone and on a computer, how it goes and the size
  // of its print. The light behind it is «Background and staging» (CheckoutStageTab).
  let {
    at,
    labels,
    values,
    disabled = false,
    onpatch,
    onprices,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    /** What the screen really has, purchase's values included. */
    values: ResolvedCheckout;
    disabled?: boolean;
    onpatch: (patch: CheckoutScreenPatch) => void;
    /** The size of prices changed: by steps the preview turns to them. */
    onprices?: () => void;
  } = $props();

  // Over a picture two columns are drawn as the picture and the order: one choice of two.
  const desktop = $derived(
    values.window.desktop === "wide" ? desktopWindow(values) : values.window.desktop
  );
  const desktops = $derived(
    screenDesktopWindows(values.scenario).filter(
      (kind) => kind !== "wide" || !isPictured(values.backdrop)
    )
  );
  const flows = $derived(screenFlows(values.scenario));
  const sizes = $derived(
    CHECKOUT_TEXT_SIZES.map((value) => ({ value, label: labels.textSizes[value] }))
  );
</script>

<section class="cb-card" data-section="phone">
  <h3>{at("checkout_layout_phone_window")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="window"
      label={at("checkout_layout_phone_window")}
      labelHidden
      value={values.window.phone}
      items={CHECKOUT_WINDOWS.map((value) => ({ value, label: labels.windows[value] }))}
      {disabled}
      onchange={(value) => onpatch({ window: { phone: value as CheckoutWindow } })}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={windowDrawing("window", item.value)} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
  </div>
</section>
<section class="cb-card" data-section="desktop">
  <h3>{at("checkout_layout_desktop_window")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="desktop"
      label={at("checkout_layout_desktop_window")}
      labelHidden
      value={desktop}
      items={desktops.map((value) => ({
        value,
        label: labels.desktopWindows[value],
      }))}
      {disabled}
      onchange={(value) => onpatch({ window: { desktop: value as CheckoutDesktopWindow } })}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={windowDrawing("desktop", item.value)} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
    {#if desktop === "wide"}
      <p class="cb-note">{at("checkout_layout_window_wide_hint")}</p>
    {:else if desktop === "split"}
      <p class="cb-note">{at("checkout_layout_window_split_hint")}</p>
    {/if}
  </div>
</section>
<section class="cb-card cb-rows" data-section="window">
  {#if flows.length > 1}
    <BuilderSettingRow label={at("checkout_layout_flow")}>
      <BuilderSegmented
        label={at("checkout_layout_flow")}
        labelHidden
        value={values.flow}
        items={flows.map((value) => ({ value, label: labels.flows[value] }))}
        {disabled}
        onchange={(value) => onpatch({ flow: value === "steps" ? "steps" : "single" })}
      />
    </BuilderSettingRow>
  {/if}
  <BuilderSettingRow label={at("checkout_layout_title_size")}>
    <BuilderStepSlider
      label={at("checkout_layout_title_size")}
      value={values.typography.title}
      items={sizes}
      {disabled}
      onchange={(value) => onpatch({ typography: { title: value as CheckoutTextSize } })}
    />
  </BuilderSettingRow>
  {#if offersPriceSize(values)}
    <BuilderSettingRow label={at("checkout_layout_price_size")}>
      <BuilderStepSlider
        label={at("checkout_layout_price_size")}
        value={values.typography.price}
        items={sizes}
        {disabled}
        onchange={(value) => {
          onpatch({ typography: { price: value as CheckoutTextSize } });
          onprices?.();
        }}
      />
    </BuilderSettingRow>
  {/if}
</section>
