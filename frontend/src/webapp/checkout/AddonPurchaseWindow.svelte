<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { DialogOptionsSkeleton, EmptyCard } from "$components/patterns/webapp/index.js";
  import type { CheckoutLayout } from "$lib/checkout/layout.js";
  import {
    isClassicCheckoutLayout,
    localizedText,
    preselectIndex,
    resolveCheckoutScenario,
    rollsValues,
    withNeededBlocks,
    type CheckoutDevice,
    type ResolvedCheckoutBlock,
  } from "$lib/checkout/resolve.js";
  import type { PlanView, TariffView, Translate } from "$lib/webapp/types.js";
  import { unitPluralBucket } from "$lib/webapp/plurals.js";
  import { formatTrafficGb } from "$lib/webapp/formatters.js";
  import { planKey } from "$lib/webapp/tariffs.js";
  import CheckoutWindow from "./CheckoutWindow.svelte";
  import CheckoutAddonPackages, {
    type CheckoutAddonPackage,
  } from "./blocks/CheckoutAddonPackages.svelte";
  import CheckoutLead from "./blocks/CheckoutLead.svelte";
  import CheckoutAddonResult from "./blocks/CheckoutAddonResult.svelte";
  import { addonResult, type AddonLimit } from "./addonResult.js";
  import { buildTariffOptions } from "./checkoutTariffs.js";
  import { createPromoInUse } from "./promoInUse.svelte.js";
  import { uniqueKeys } from "./uniqueKeys.js";

  // A device or traffic top-up drawn from the blocks of a template: the packages
  // (with what the limit becomes and the notes about it) in the add-on block,
  // payment parts in their own blocks. `AddonPurchaseDialog` draws the classic one.
  let {
    open,
    title,
    description = "",
    onclose,
    className,
    layout = null,
    device = "phone",
    contained = false,
    lang = "ru",
    loading,
    emptyText,
    skeletonNote = false,
    plans,
    selectedPlan,
    onSelectPlan,
    busy = false,
    promoInUse = false,
    packageLabel,
    packageOf,
    tariffKey = "",
    tariffName = "",
    tariffOrder = [],
    limit = null,
    limitName = "",
    trafficMultiplier = 1,
    before,
    after,
    controls,
    t,
  }: {
    open: boolean;
    title: string;
    description?: string;
    onclose: () => void;
    className: string;
    /** The template to draw with; none or "classic" draws nothing. */
    layout?: CheckoutLayout | null;
    device?: CheckoutDevice;
    contained?: boolean;
    lang?: string;
    loading: boolean;
    emptyText: string;
    skeletonNote?: boolean;
    plans: PlanView[];
    selectedPlan: PlanView | null;
    onSelectPlan: (plan: PlanView) => void;
    busy?: boolean;
    /** A promo code is applied, typed or failed: its row stays visible in any template. */
    promoInUse?: boolean;
    packageLabel: string;
    packageOf: (plan: PlanView) => CheckoutAddonPackage;
    /** The tariff the add-on belongs to: its colour leads the window. */
    tariffKey?: string;
    tariffName?: string;
    /** Keys of the store's tariffs: the window's picture follows the tariff's place. */
    tariffOrder?: readonly string[];
    /** What the customer has now; null when it is unlimited or unknown. */
    limit?: AddonLimit | null;
    /** The store's own name of premium traffic. */
    limitName?: string;
    /** More gigabytes than the package names, from an applied promo code. */
    trafficMultiplier?: number;
    /** Notes: what the customer already has, what happens to the purchase. */
    before?: Snippet;
    after?: Snippet;
    /** Payment controls: everything (classic, `null`) or one template block. */
    controls: Snippet<[ResolvedCheckoutBlock | null]>;
    t: Translate;
  } = $props();

  const templated = $derived(layout && !isClassicCheckoutLayout(layout) ? layout : null);
  const promo = createPromoInUse(
    () => open,
    () => promoInUse
  );
  const resolved = $derived(
    templated &&
      withNeededBlocks(
        resolveCheckoutScenario(templated, "addon"),
        promo.visible ? [{ type: "promo", view: "row" }] : []
      )
  );
  const ready = $derived(!loading && plans.length > 0);
  const BLOCKS = ["addons", "promo", "balance", "methods", "summary", "text", "divider"];
  // Two packages may come with one key: each keeps a key of its own, and a choice
  // always buys the package that was pressed.
  const keys = $derived(uniqueKeys(plans, planKey));
  const packages = $derived(plans.map((plan, index) => ({ ...packageOf(plan), key: keys[index] })));
  const selectedKey = $derived.by(() => {
    if (!selectedPlan) return "";
    const exact = plans.indexOf(selectedPlan);
    const index =
      exact >= 0 ? exact : plans.findIndex((plan) => planKey(plan) === planKey(selectedPlan));
    return keys[index] || "";
  });
  // One package and a screen that skips single choices: nothing to choose,
  // the add-on block only names what is bought (and steps skip it).
  const single = $derived(Boolean(resolved?.skip_single_choice) && plans.length === 1);
  const noop = () => {};

  /** A package as a period: its size (devices or gigabytes) and price. */
  function packageSize(plan: PlanView) {
    const size = Number(plan.device_count || plan.traffic_gb || plan.months || 0);
    return { price: Number(plan.price || 0), months: size };
  }

  // On every opening, once the packages are in, one is selected: the first
  // listed, as in the classic window. Purchase's rule is about periods and is
  // not inherited ("the longest" would pick the dearest package); only a rule
  // written for this very screen counts.
  let preselectedFor = "";
  $effect(() => {
    if (!open) {
      preselectedFor = "";
      return;
    }
    if (!resolved || !ready) return;
    const identity = plans.map((plan) => String(planKey(plan))).join(",");
    if (identity === preselectedFor) return;
    preselectedFor = identity;
    const rule = templated?.scenarios.addon?.preselect || "last_paid";
    const plan = plans[Math.max(0, preselectIndex(plans.map(packageSize), rule))];
    const current = untrack(() => selectedPlan);
    if (plan && (!current || planKey(plan) !== planKey(current))) onSelectPlan(plan);
  });

  // "3 → 6 devices", where the template asks for it and the sum is known.
  const result = $derived(addonResult(limit, selectedPlan, trafficMultiplier));
  const largest = $derived(
    Math.max(0, ...plans.map((plan) => addonResult(limit, plan, trafficMultiplier)?.to || 0))
  );
  const resultShown = $derived(
    Boolean(
      ready && result && resolved?.blocks.some((block) => block.type === "addons" && block.result)
    )
  );
  const resultCaption = $derived.by(() => {
    if (!result) return "";
    const what =
      result.kind === "devices"
        ? t(`wa_co_device_word_${unitPluralBucket(result.to, lang)}`)
        : (result.kind === "premium_traffic" && limitName) || t("wa_co_result_traffic");
    return tariffName
      ? t("wa_co_result_in_tariff", { what, tariff: tariffName })
      : t("wa_co_result_after", { what });
  });

  /** The package in poster print over the picture, whether the limit is known or not. */
  const strip = $derived(
    Boolean(resolved?.blocks.some((block) => block.type === "addons" && block.view === "strip"))
  );
  const posterCaption = $derived.by(() => {
    if (!result || !strip) return resultCaption;
    const what =
      result.kind === "devices"
        ? t(`wa_co_device_word_${unitPluralBucket(result.to, lang)}`)
        : (result.kind === "premium_traffic" && limitName) || t("wa_co_result_traffic");
    return chosen?.until ? `${what} ${t("wa_co_until_date", { date: chosen.until })}` : what;
  });

  // The bar names the package and its term next to the button.
  const bar = $derived(
    Boolean(resolved?.blocks.some((block) => block.type === "summary" && block.view === "bar"))
  );
  const chosen = $derived(ready && selectedPlan ? packageOf(selectedPlan) : null);
  /** Bars count the devices where the template asks for them. */
  const scale = $derived(
    Boolean(resolved?.blocks.some((block) => block.type === "addons" && block.scale))
  );
  const bonusGb = $derived(Number(selectedPlan?.traffic_bonus_gb || 0));
  /** What else is known of the package, for a plate: how much it adds and until when. */
  const plateCells = $derived(
    !chosen || !result
      ? []
      : [
          result.kind === "devices" && bonusGb > 0
            ? {
                key: "traffic",
                label: t("wa_co_compare_traffic"),
                value: `+${formatTrafficGb(bonusGb)}`,
              }
            : { key: "added", label: t("wa_co_added"), value: chosen.value },
          chosen.until
            ? { key: "until", label: t("wa_co_lasts_until"), value: chosen.until }
            : { key: "when", label: t("wa_co_right_after"), value: t("wa_co_after_payment") },
        ]
  );

  const barDetail = $derived(
    chosen?.until ? t("wa_co_until_date", { date: chosen.until }) : chosen?.hint || ""
  );
  // The window takes the colour of the customer's tariff; there is no tariff to choose here.
  const tariffs = $derived(
    templated?.tariffs[tariffKey]
      ? buildTariffOptions(
          [{ key: tariffKey, title: tariffName } as TariffView],
          [],
          templated.tariffs,
          t,
          lang
        )
      : []
  );

  function selectPackage(key: string) {
    const plan = plans[keys.indexOf(key)];
    if (plan) onSelectPlan(plan);
  }
</script>

{#snippet state()}
  {#if loading}
    <DialogOptionsSkeleton
      label={t("wa_tariff_options_loading")}
      rows={3}
      showNote={skeletonNote}
    />
  {:else if !plans.length}
    <EmptyCard>{emptyText}</EmptyCard>
  {/if}
{/snippet}

<!-- Above the add-ons, not among them: rows may share their card with the promo code. -->
{#snippet addonsResult()}
  {#if resultShown && result}
    <CheckoutAddonResult
      {result}
      {largest}
      caption={posterCaption}
      poster={strip}
      tag={tariffName}
      note={resultCaption}
      cells={plateCells}
      {scale}
      animated={rollsValues(resolved)}
      {t}
    />
  {:else if strip && chosen}
    <CheckoutLead
      title={chosen.title}
      tag={tariffName}
      text={chosen.until ? t("wa_co_until_date", { date: chosen.until }) : chosen.hint}
    />
  {/if}
{/snippet}

{#snippet addonBlock(block: ResolvedCheckoutBlock)}
  <CheckoutAddonPackages
    view={block.view}
    label={localizedText(block.label, lang) || packageLabel}
    caption={localizedText(block.label, lang)}
    {packages}
    {single}
    hints={!bar}
    {selectedKey}
    disabled={busy}
    {t}
    onSelect={selectPackage}
  />
  {@render before?.()}
  {@render after?.()}
{/snippet}

{#snippet paymentBlock(block: ResolvedCheckoutBlock)}
  {@render controls(block)}
{/snippet}

{#if resolved}
  <CheckoutWindow
    {resolved}
    {device}
    {open}
    {contained}
    onclose={contained ? noop : onclose}
    {t}
    {lang}
    {title}
    subtitle={(resultShown || strip) && tariffName ? "" : description}
    {tariffs}
    {tariffOrder}
    selectedTariffKey={tariffKey}
    about={limit ? (limit.kind === "devices" ? "devices" : "traffic") : ""}
    barTitle={chosen?.title || ""}
    {barDetail}
    recap={bar && chosen ? { title: chosen.title, detail: barDetail, price: chosen.price } : null}
    hasAddons={ready && !single}
    blockTypes={ready ? BLOCKS : []}
    top={state}
    aboveAddons={resultShown || strip ? addonsResult : undefined}
    addons={addonBlock}
    payment={paymentBlock}
    class={className}
  />
{/if}
