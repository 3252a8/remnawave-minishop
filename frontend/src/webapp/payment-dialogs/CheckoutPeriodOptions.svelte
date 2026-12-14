<script module lang="ts">
  import type { PlanView } from "$lib/webapp/types.js";

  export type CheckoutPeriodOption = {
    key: string | number;
    plan: PlanView;
    title: string;
    subtitle: string;
    checkoutPlan: PlanView | null;
    promoPlans: { base: PlanView; discounted: PlanView } | null;
    unitPricePlan: PlanView | null;
    unitPriceSuffix: string;
  };

  export type CheckoutRenewalOption = {
    label: string;
    hint: string;
    bonusLabel: string;
    warning: string;
  };
</script>

<script lang="ts">
  import { CheckCircle2 } from "$components/ui/icons.js";
  import HwidRenewalOption from "./HwidRenewalOption.svelte";
  import CheckoutPeriodPrice from "./CheckoutPeriodPrice.svelte";
  import { checkoutWindows } from "../checkout/checkoutTemplate.svelte.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { checkoutHaptics } from "$lib/checkout/haptics.js";

  let {
    options = [],
    selectedKey = "",
    renewalOption = null,
    renewalUnavailableNote = "",
    renewHwidDevices = $bindable(true),
    animated = true,
    method = "",
    updateIntervalMs = 0,
    onSelect = () => {},
    view = "tiles",
    badgeIndex = -1,
    perMonth = true,
    skipSingle = false,
    wholeUnits = false,
    untilText = "",
    lang = "ru",
    caption = "",
    t = (key) => key,
  }: {
    options?: CheckoutPeriodOption[];
    selectedKey?: string | number;
    renewalOption?: CheckoutRenewalOption | null;
    renewalUnavailableNote?: string;
    renewHwidDevices?: boolean;
    animated?: boolean;
    method?: string;
    updateIntervalMs?: number;
    onSelect?: (plan: PlanView) => void;
    /** Checkout templates: how the periods are drawn and which one is marked. */
    view?: string;
    badgeIndex?: number;
    perMonth?: boolean;
    skipSingle?: boolean;
    /** Per-month prices in whole units from 100 up (template views). */
    wholeUnits?: boolean;
    /** When the subscription ends after paying for the selected period. */
    untilText?: string;
    lang?: string;
    /** The block's own caption, where the view has a label of its own to replace. */
    caption?: string;
    t?: Translate;
  } = $props();
  // Inside a templated window a new period ticks; elsewhere this is silent.
  const haptics = checkoutHaptics();
  function select(plan: PlanView) {
    if (options.find((option) => option.plan === plan)?.key !== selectedKey) haptics.selection();
    onSelect(plan);
  }
  const windows = $derived(checkoutWindows());
  // One period and a screen that skips single choices: name it, offer nothing.
  const single = $derived(skipSingle && options.length === 1);
  const wholeUnitPlan = $derived(wholeUnits ? windows?.wholeUnitPlan : undefined);
  const shown = $derived(
    options.map((option) =>
      wholeUnitPlan ? { ...option, unitPricePlan: wholeUnitPlan(option.unitPricePlan) } : option
    )
  );
</script>

<HwidRenewalOption
  option={renewalOption}
  unavailableNote={renewalUnavailableNote}
  bind:checked={renewHwidDevices}
  {t}
/>
{#if windows && (view !== "tiles" || single)}
  <windows.CheckoutPeriodChoice
    {view}
    options={shown}
    {selectedKey}
    {badgeIndex}
    {perMonth}
    {single}
    {untilText}
    {lang}
    {caption}
    {method}
    {t}
    onSelect={select}
  />
{:else}<div class="period-grid period-grid-two-columns">
    {#each shown as option, index (option.key)}
      <button
        class:active={selectedKey === option.key}
        class="period-card"
        type="button"
        onclick={() => select(option.plan)}
      >
        {#if index === badgeIndex}<span class="co-pill is-best period-card-badge"
            >{t("wa_co_best_value")}</span
          >{/if}
        <strong>{option.title}</strong>
        {#if option.subtitle}
          <em>{option.subtitle}</em>
        {/if}
        <CheckoutPeriodPrice
          plan={option.checkoutPlan}
          promoPlans={option.promoPlans}
          unitPricePlan={perMonth ? option.unitPricePlan : null}
          unitPriceSuffix={option.unitPriceSuffix}
          {method}
          {animated}
          {updateIntervalMs}
        />
        {#if selectedKey === option.key}
          <CheckCircle2 size={18} />
        {/if}
      </button>
    {/each}
  </div>{/if}
