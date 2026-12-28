<script lang="ts">
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { scrollRow } from "../scrollRow.js";
  import { ChevronRight } from "$components/ui/icons.js";
  import CheckoutPrice from "./CheckoutPrice.svelte";
  import { isTrafficPlan, periodSavingPercent } from "$lib/checkout/resolve.js";
  import { checkoutUnitPrice } from "$lib/webapp/checkoutUnitPrice.js";
  import { isStarsPaymentMethod } from "$lib/webapp/tariffs.js";
  import type { PlanView, Translate } from "$lib/webapp/types.js";
  import type { CheckoutPeriodOption } from "../../payment-dialogs/CheckoutPeriodOptions.svelte";
  import {
    periodShortLabel,
    priceMethod,
    unitPriceText,
    wholeUnitPlan,
  } from "../checkoutTariffs.js";
  import { tileSpans } from "../tileSpans.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { revealInCheckout } from "../revealInCheckout.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";

  let {
    view,
    options,
    selectedKey,
    badgeIndex = -1,
    perMonth = true,
    method: chosenMethod = "",
    single = false,
    untilText = "",
    lang = "ru",
    caption = "",
    t,
    onSelect,
  }: {
    /** Only one period and the template skips single choices: name it without controls. */
    single?: boolean;
    untilText?: string;
    lang?: string;
    /** Replaces the built-in "Term" label of the row and of a single period. */
    caption?: string;
    view: string;
    options: CheckoutPeriodOption[];
    selectedKey: string | number;
    badgeIndex?: number;
    perMonth?: boolean;
    method?: string;
    t: Translate;
    onSelect: (plan: PlanView) => void;
  } = $props();

  let rowOpen = $state(false);
  const traffic = $derived(isTrafficPlan(options[0]?.plan));
  const label = $derived(t(traffic ? "wa_co_package_choice" : "wa_co_period_choice"));
  const frame = checkoutFrame();
  const name = $derived(caption || t(traffic ? "wa_co_package_label" : "wa_co_period_label"));
  const plans = $derived(options.map((option) => option.plan));
  const priciest = $derived(
    plans.reduce<PlanView | null>(
      (max, plan) => (Number(plan.price || 0) > Number(max?.price || 0) ? plan : max),
      plans[0] || null
    )
  );
  const method = $derived(priceMethod(priciest, chosenMethod));
  const selectedIndex = $derived(options.findIndex((option) => option.key === selectedKey));
  const selected = $derived(selectedIndex >= 0 ? options[selectedIndex] : null);
  const best = $derived(badgeIndex >= 0 ? options[badgeIndex] : null);
  // "Featured" needs an option to feature; without one the cards are all alike.
  const shown = $derived(view === "featured" && (!best || single) ? "cards" : view);
  const others = $derived(options.filter((option) => option !== best));
  const spans = $derived(tileSpans(others.length));

  function pick(option: CheckoutPeriodOption) {
    onSelect(option.plan);
    rowOpen = false;
  }

  const stars = $derived(isStarsPaymentMethod(method));
  /** The amount a price shows, in the currency it is shown in. */
  const amount = (plan: PlanView | null) =>
    Number((stars && plan?.stars_price) || plan?.price || 0);

  /** The dearest unit price of the choice, when the featured option beats it: "instead of 190 ₽". */
  const dearest = $derived.by(() => {
    if (!best?.unitPricePlan) return "";
    const units = options
      .map((option) => {
        const plan = option.promoPlans?.discounted ?? option.checkoutPlan;
        return plan && wholeUnitPlan(checkoutUnitPrice(plan, option.plan, traffic, stars));
      })
      .filter((plan): plan is PlanView => Boolean(plan));
    const top = units.reduce<PlanView | null>(
      (max, plan) => (amount(plan) > amount(max) ? plan : max),
      null
    );
    return top && amount(top) - amount(best.unitPricePlan) > 0.005 ? unitPriceText(top, stars) : "";
  });

  function saving(index: number): string {
    const percent = periodSavingPercent(plans, index);
    return percent > 0 ? `−${percent}%` : "";
  }
</script>

{#snippet price(option: CheckoutPeriodOption)}
  {#if option.promoPlans}
    <span class="promo-price-pair">
      <s><CheckoutPrice plan={option.promoPlans.base} {method} /></s>
      <b><CheckoutPrice plan={option.promoPlans.discounted} {method} /></b>
    </span>
  {:else}
    <CheckoutPrice plan={option.checkoutPlan} {method} />
  {/if}
{/snippet}

{#snippet unit(option: CheckoutPeriodOption)}
  {#if perMonth && option.unitPricePlan}
    <span class="co-unit-price">
      <CheckoutPrice plan={option.unitPricePlan} {method} />
      {option.unitPriceSuffix}
    </span>
  {/if}
{/snippet}

{#snippet list(keys: boolean)}
  <div
    class="co-option-list co-period-list"
    role="radiogroup"
    aria-label={label}
    {@attach keys && radioGroupKeys}
  >
    {#each options as option, index (option.key)}
      <button
        type="button"
        class={["co-option co-period-row", { "is-active": option.key === selectedKey }]}
        role="radio"
        aria-checked={option.key === selectedKey}
        onclick={() => pick(option)}
      >
        <span class="co-option-main">
          <span class="co-option-title">
            <b>{option.title}</b>
            {#if index === badgeIndex}<span class="co-pill is-best">{t("wa_co_best_value")}</span
              >{/if}
          </span>
          {#if option.subtitle}<span class="co-option-sub">{option.subtitle}</span>{/if}
          {@render unit(option)}
        </span>
        <b class="co-option-price">{@render price(option)}</b>
      </button>
    {/each}
  </div>
{/snippet}

<!-- A month costs what it costs: its tile does not repeat the price as a price per month. -->
{#snippet tileUnit(option: CheckoutPeriodOption)}
  {const charged = $derived(option.promoPlans?.discounted ?? option.checkoutPlan)}
  {#if perMonth && option.unitPricePlan && amount(option.unitPricePlan) === amount(charged)}
    <span class="co-unit-price">{option.unitPriceSuffix}</span>
  {:else if perMonth && option.unitPricePlan}
    <span class="co-unit-price">
      <CheckoutPrice plan={option.unitPricePlan} {method} />
      {t(traffic ? "wa_co_per_gb" : "wa_co_per_month_short")}
    </span>
  {/if}
{/snippet}

{#snippet featuredUnit(option: CheckoutPeriodOption)}
  {#if perMonth && option.unitPricePlan}
    <span class="co-unit-price">
      <CheckoutPrice plan={option.unitPricePlan} {method} />
      {dearest
        ? t(traffic ? "wa_co_gb_instead" : "wa_co_month_instead", { price: dearest })
        : option.unitPriceSuffix}
    </span>
  {/if}
{/snippet}

{#if single && view !== "switch"}
  <div class="co-group co-period-single">
    {#each options as option (option.key)}
      <div class="co-group-row">
        <span class="co-option-main">
          <b>{name}</b>
          <span class="co-option-sub">{option.title}</span>
          {@render unit(option)}
        </span>
        <b class="co-option-price">{@render price(option)}</b>
      </div>
    {/each}
  </div>
{:else if shown === "featured" && best}
  <!-- The option the badge points at is a wide card of its own under the
       others, so the order on screen is the order of the arrow keys. -->
  <div
    class={["co-tiles co-period-featured", { "is-line": others.length <= 3 }]}
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
  >
    {#each others as option, index (option.key)}
      <button
        type="button"
        class={["co-tile co-period-tile", { "is-active": option.key === selectedKey }]}
        role="radio"
        aria-checked={option.key === selectedKey}
        style:--co-span={spans[index]}
        onclick={() => pick(option)}
      >
        <span class="co-period-card-title">{option.title}</span>
        <b class="co-period-card-price">{@render price(option)}</b>
        {@render tileUnit(option)}
      </button>
    {/each}
    <button
      type="button"
      class={["co-tile co-period-tile is-featured", { "is-active": best.key === selectedKey }]}
      role="radio"
      aria-checked={best.key === selectedKey}
      onclick={() => pick(best)}
    >
      <span class="co-period-featured-name">
        <b>{best.title}</b>
        <span class="co-save">{saving(badgeIndex) || t("wa_co_best_value")}</span>
      </span>
      <b class="co-period-featured-price">{@render price(best)}</b>
      {@render featuredUnit(best)}
    </button>
  </div>
{:else if view === "strip"}
  <CheckoutStrip
    cells={options.map((option, index) => ({
      key: String(option.key),
      label: option.title,
      text: unitPriceText(
        option.promoPlans?.discounted ?? option.checkoutPlan ?? option.plan,
        stars
      ),
      mark: index === badgeIndex ? saving(index) || t("wa_co_best_value") : "",
    }))}
    selectedKey={String(selectedKey)}
    {label}
    caption={frame.glass && frame.wide && !caption ? name : ""}
    onSelect={(key) => {
      const option = options.find((item) => String(item.key) === key);
      if (option) pick(option);
    }}
  >
    {#snippet value(_cell, index)}
      {@render price(options[index])}
      {#if perMonth}{@render tileUnit(options[index])}{/if}
    {/snippet}
  </CheckoutStrip>
{:else if view === "switch"}
  <div class="co-period-switch">
    <div
      class="co-segmented"
      role="radiogroup"
      aria-label={label}
      hidden={single}
      {@attach radioGroupKeys}
      {@attach scrollRow}
    >
      {#each options as option, index (option.key)}
        <button
          type="button"
          role="radio"
          aria-checked={option.key === selectedKey}
          class={{ "is-active": option.key === selectedKey }}
          onclick={() => pick(option)}
        >
          <span>{periodShortLabel(option.plan, t, lang)}</span>
          {#if index === badgeIndex && saving(index)}<small class="co-saving">{saving(index)}</small
            >{/if}
        </button>
      {/each}
    </div>
    {#if selected}
      <div class="co-period-total">
        <span class="co-period-total-main">
          {#if single}<span class="co-option-sub co-period-name">{selected.title}</span>{/if}
          <b class="co-price-big">{@render price(selected)}</b>
          {#if untilText}
            <small class="co-period-until">{t("wa_co_valid_until", { date: untilText })}</small>
          {:else}
            {@render unit(selected)}
          {/if}
        </span>
        {#if perMonth && best && best.key !== selectedKey && best.unitPricePlan}
          <span class="co-period-hint">
            {t("wa_co_best_is", { period: best.title })}
            <b
              ><CheckoutPrice plan={best.unitPricePlan} {method} />
              {best.unitPriceSuffix}</b
            >
          </span>
        {/if}
      </div>
    {/if}
  </div>
{:else if shown === "cards"}
  <!-- Every card has the same three lines (period, price, per month), so all
       cards are as tall as each other; they wrap into rows instead of
       running off the window's edge. -->
  <div
    class="co-period-cards"
    role="radiogroup"
    aria-label={label}
    {@attach radioGroupKeys}
    style:--co-cards={options.length === 4 ? 2 : Math.min(3, options.length)}
    style:--co-cards-wide={options.length <= 4 ? options.length : 3}
  >
    {#each options as option, index (option.key)}
      <button
        type="button"
        class={["co-period-card", { "is-active": option.key === selectedKey }]}
        role="radio"
        aria-checked={option.key === selectedKey}
        onclick={() => pick(option)}
      >
        {#if index === badgeIndex}<span class="co-pill is-best">{t("wa_co_best_value")}</span>{/if}
        <span class="co-period-card-title">{option.title}</span>
        <b class="co-period-card-price">{@render price(option)}</b>
        {#if perMonth}
          <span class="co-period-card-unit"
            >{#if option.unitPricePlan}{@render unit(option)}{:else}&nbsp;{/if}</span
          >
        {/if}
      </button>
    {/each}
  </div>
{:else if view === "row"}
  <div class={["co-disclosure", { "is-open": rowOpen }]}>
    <button
      type="button"
      class="co-row-button"
      aria-expanded={rowOpen}
      onclick={() => (rowOpen = !rowOpen)}
    >
      <span class="co-row-label">{name}</span>
      <span class="co-row-value">
        {selected?.title || ""}
        <ChevronRight size={16} />
      </span>
    </button>
    {#if rowOpen}
      <div class="co-disclosure-body" {@attach revealInCheckout}>{@render list(false)}</div>
    {/if}
  </div>
{:else}
  {@render list(true)}
{/if}
