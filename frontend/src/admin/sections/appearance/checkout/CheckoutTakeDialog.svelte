<script lang="ts">
  import { Dialog } from "$components/ui/index.js";
  import type { CheckoutBlockType, CheckoutLayout, CheckoutScenario } from "$lib/checkout/layout";
  import { resolveCheckoutScenario } from "$lib/checkout/resolve";
  import { sameScreen } from "$lib/admin/checkoutScreens";
  import type { CheckoutLayoutItem } from "$lib/admin/checkoutLayoutsApi";
  import type { Translate } from "$lib/webapp/types";
  import CheckoutLayoutThumb from "./CheckoutLayoutThumb.svelte";
  import CheckoutOptionCards from "./CheckoutOptionCards.svelte";
  import { blockViewLabel, layoutName, type CheckoutLabels } from "./checkoutLabels";

  // Whose design a screen takes: the same screen of any other template. One tap takes
  // it whole, and everything in it stays editable.
  let {
    at,
    labels,
    open,
    layout,
    screen,
    templates,
    currentLang = "ru",
    ontake,
    onclose,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    open: boolean;
    layout: CheckoutLayout;
    screen: CheckoutScenario;
    /** Every other template: built-in and custom. */
    templates: CheckoutLayoutItem[];
    currentLang?: string;
    ontake: (item: CheckoutLayoutItem) => void;
    onclose: () => void;
  } = $props();

  // The block that tells one template's screen from another's.
  const MAIN_BLOCK: Record<CheckoutScenario, CheckoutBlockType> = {
    first_purchase: "tariffs",
    renewal: "periods",
    tariff_change: "tariffs",
    addon: "addons",
    balance_topup: "methods",
    gift: "tariffs",
  };

  function summary(item: CheckoutLayoutItem): string {
    const resolved = resolveCheckoutScenario(item.layout, screen);
    const main = resolved.blocks.find((block) => block.type === MAIN_BLOCK[screen]);
    return [
      labels.windows[resolved.window.phone],
      resolved.flow === "steps" ? labels.flows.steps : "",
      main ? blockViewLabel(labels, main.type, main.view, screen) : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  const items = $derived(
    templates.map((item) => ({
      value: item.key,
      label: layoutName(labels, item.key, item.name, currentLang),
      hint: summary(item),
    }))
  );
  const current = $derived(
    open ? (templates.find((item) => sameScreen(layout, screen, item.layout))?.key ?? "") : ""
  );

  function take(key: string) {
    const item = templates.find((entry) => entry.key === key);
    if (item) ontake(item);
  }
</script>

<Dialog
  {open}
  portal
  class="admin-dialog cb-take-dialog"
  title={at("checkout_layout_take")}
  description={at("checkout_layout_take_hint", { screen: labels.scenarios[screen].label })}
  closeLabel={at("close")}
  {onclose}
>
  <CheckoutOptionCards
    kind="source"
    label={at("checkout_layout_source_label")}
    labelHidden
    value={current}
    {items}
    onchange={take}
  >
    {#snippet drawing(option)}
      {const item = $derived(templates.find((entry) => entry.key === option.value))}
      {#if item}<CheckoutLayoutThumb layout={item.layout} scenario={screen} />{/if}
    {/snippet}
  </CheckoutOptionCards>
</Dialog>
