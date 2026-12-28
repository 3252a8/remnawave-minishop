<script lang="ts">
  import type { CheckoutBlockType, CheckoutScenario } from "$lib/checkout/layout";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import { viewDrawing } from "./checkoutDrawings";

  // How a block looks in one of its views, for the cards that choose the view.
  let {
    type,
    view,
    screen = "first_purchase",
    active = false,
  }: {
    type: CheckoutBlockType;
    view: string;
    /** One view may look different on another screen: an add-on purchase lists packages. */
    screen?: CheckoutScenario;
    active?: boolean;
  } = $props();
</script>

<BuilderDrawing shapes={viewDrawing(type, view, screen)} {active} />
