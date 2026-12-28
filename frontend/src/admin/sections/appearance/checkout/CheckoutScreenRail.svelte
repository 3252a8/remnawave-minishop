<script lang="ts">
  import { CHECKOUT_SCENARIOS, type CheckoutScenario } from "$lib/checkout/layout";
  import { BASE_SCREEN, type CheckoutEditorStep } from "$lib/admin/checkoutScreens";
  import type { Translate } from "$lib/webapp/types";
  import BuilderRail from "../../../builder/BuilderRail.svelte";
  import { STEP_ICONS } from "./checkoutIcons";
  import type { CheckoutLabels } from "./checkoutLabels";

  // What the screens share and the screens themselves. The second line says whether a
  // screen repeats purchase.
  let {
    at,
    labels,
    step,
    changed,
    errorStep = null,
    plain = false,
    special = false,
    compact = false,
    onselect,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    step: CheckoutEditorStep;
    /** The screens that differ from purchase. */
    changed: Record<CheckoutScenario, boolean>;
    errorStep?: CheckoutEditorStep | null;
    /** Classic: its screens have nothing of their own. */
    plain?: boolean;
    /** The template has a special style of the window, on. */
    special?: boolean;
    /** Only the icons, to leave room for a wide preview; a name shows under the pointer. */
    compact?: boolean;
    onselect: (step: CheckoutEditorStep) => void;
  } = $props();

  function stateOf(screen: CheckoutScenario): string {
    if (screen === BASE_SCREEN) return at("checkout_layout_screen_base");
    return changed[screen] && !plain
      ? at("checkout_layout_screen_changed")
      : at("checkout_layout_screen_same");
  }
  const groups = $derived([
    {
      items: [
        {
          id: "template",
          name: at("checkout_layout_step_template"),
          line: plain ? "" : at("checkout_layout_step_template_about"),
          icon: STEP_ICONS.template,
        },
      ],
    },
    {
      heading: at("checkout_layout_screens"),
      items: CHECKOUT_SCENARIOS.map((screen) => ({
        id: screen,
        name: labels.scenarios[screen].short,
        line: stateOf(screen),
        icon: STEP_ICONS[screen],
        changed: screen !== BASE_SCREEN && changed[screen] && !plain,
      })),
    },
    {
      heading: at("checkout_layout_style_group"),
      items: [
        {
          id: "style",
          name: at("checkout_layout_step_style"),
          line: special ? at("checkout_layout_style_on") : at("checkout_layout_style_off"),
          icon: STEP_ICONS.style,
          changed: special,
        },
      ],
    },
  ]);
</script>

<BuilderRail
  label={at("checkout_layout_screens")}
  {groups}
  current={step}
  errorId={errorStep}
  {compact}
  onselect={(id) => onselect(id as CheckoutEditorStep)}
/>
