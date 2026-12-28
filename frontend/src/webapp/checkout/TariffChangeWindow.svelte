<script lang="ts">
  import type { Snippet } from "svelte";
  import { EmptyCard, PaymentMethodPicker } from "$components/patterns/webapp/index.js";
  import type { CheckoutLayout } from "$lib/checkout/layout.js";
  import { createCheckoutHaptics } from "$lib/appearance/haptics.js";
  import {
    currentCheckoutDevice,
    localizedText,
    resolveCheckoutScenario,
    rollsValues,
    type ResolvedCheckoutBlock,
  } from "$lib/checkout/resolve.js";
  import { actionKey, priceLabel, tariffLimitFacts } from "$lib/webapp/tariffs.js";
  import type {
    PaymentMethodView,
    TariffChangeAction,
    TariffChangeOptions,
    TariffChangeTarget,
    TariffView,
    Translate,
  } from "$lib/webapp/types.js";
  import CheckoutWindow from "./CheckoutWindow.svelte";
  import CheckoutChangePay from "./blocks/CheckoutChangePay.svelte";
  import CheckoutCompare from "./blocks/CheckoutCompare.svelte";
  import CheckoutMethodChoice from "./blocks/CheckoutMethodChoice.svelte";
  import CheckoutStrategy from "./blocks/CheckoutStrategy.svelte";
  import CheckoutTariffPair from "./blocks/CheckoutTariffPair.svelte";
  import type { CheckoutTone } from "$lib/appearance/art/pictures.js";
  import { colouredTariffs } from "./checkoutAccent.js";
  import { picturedTariffs } from "./checkoutPictures.js";
  import { buildTariffOptions, priceMethod } from "./checkoutTariffs.js";
  import { limitKinds } from "./limitChange.js";
  import { tariffChangeTile } from "./tariffChangeText.js";
  import { withoutRepeats } from "./uniqueKeys.js";

  let {
    layout,
    open = false,
    contained = false,
    device = currentCheckoutDevice(),
    options,
    selectedTarget = $bindable(null),
    selectedAction = $bindable(null),
    methods = [],
    selectedMethod = "",
    methodSelected = false,
    busy = false,
    title,
    subtitle = "",
    endDate = "",
    tariffOrder = [],
    t,
    lang = "ru",
    actionTitle,
    onSelectMethod,
    onContinue,
    onclose,
    loading,
  }: {
    layout: CheckoutLayout;
    open?: boolean;
    contained?: boolean;
    device?: "phone" | "desktop";
    options: TariffChangeOptions | null;
    selectedTarget?: TariffChangeTarget | null;
    selectedAction?: TariffChangeAction | null;
    methods?: PaymentMethodView[];
    selectedMethod?: string;
    methodSelected?: boolean;
    busy?: boolean;
    title: string;
    /** Which tariff the customer has now. */
    subtitle?: string;
    /** When the subscription ends now, dd.mm.yyyy: paying the difference keeps it. */
    endDate?: string;
    /** Keys of the store's tariffs: a tariff keeps its picture on every screen. */
    tariffOrder?: readonly string[];
    t: Translate;
    lang?: string;
    actionTitle: (action: TariffChangeAction | null) => string;
    onSelectMethod: (id: string) => void;
    onContinue: () => void;
    onclose: () => void;
    /** Drawn while the options load. */
    loading?: Snippet;
  } = $props();

  const screen = $derived(resolveCheckoutScenario(layout, "tariff_change"));
  const pair = $derived(
    screen.blocks.some((block) => block.type === "tariffs" && block.view === "pair")
  );
  const poster = $derived(
    screen.blocks.some((block) => block.type === "tariffs" && block.view === "poster")
  );
  // Two cards say what changes even with one target: nothing there is skipped.
  const resolved = $derived(pair ? { ...screen, skip_single_choice: false } : screen);
  // A method is chosen by its id, so a copy of one offers nothing new.
  const shownMethods = $derived(withoutRepeats(methods, (item) => item.id));
  // The method and the button are drawn here: they tick and tap here.
  const haptics = createCheckoutHaptics(() => (contained ? "off" : resolved.haptics));
  function selectMethod(id: string) {
    if (id !== selectedMethod) haptics.selection();
    onSelectMethod(id);
  }
  function proceed() {
    haptics.impact();
    onContinue();
  }
  const targets = $derived(
    withoutRepeats((options?.targets || []) as TariffChangeTarget[], (target) => target.tariff_key)
  );
  // Targets as tariff cards: the same card the purchase window draws.
  function tariffView(tariff: TariffChangeTarget | TariffChangeOptions["current"]): TariffView {
    return {
      ...tariff,
      key: String(tariff?.tariff_key || ""),
      title: String(tariff?.title || ""),
      description: String(tariff?.description || ""),
      billing_model: String(tariff?.billing_model || "period"),
      is_default: false,
      // 0 is "no limit", a missing one is "not told".
      monthly_gb: tariff?.monthly_gb ?? null,
      plans_count: 1,
      traffic_packages: tariff?.traffic_packages || [],
    } as TariffView;
  }
  function tariffCards(tariffs: TariffView[]) {
    const options = buildTariffOptions(tariffs, [], layout.tariffs, t, lang);
    return picturedTariffs(options, tariffOrder, screen).map((option) => ({
      ...option,
      fromPrice: "",
      fromSuffix: "",
    }));
  }
  const tariffOptions = $derived(tariffCards(targets.map(tariffView)));
  const currentOption = $derived(
    options?.current ? tariffCards([tariffView(options.current)])[0] : null
  );
  const actions = $derived((selectedTarget?.actions || []) as TariffChangeAction[]);
  const paying = $derived(selectedAction?.kind === "payment");
  const ready = $derived(Boolean(options && targets.length));
  function priceOf(action: TariffChangeAction | null): string {
    return priceLabel(action, priceMethod(action, selectedMethod));
  }
  // The button only says what it does: what is chosen stands next to it, in the
  // bar, in the order of a wide window or, on the last of the steps, above it.
  const chosen = $derived({
    title: String(selectedTarget?.title || ""),
    detail: selectedAction ? t(paying ? "wa_co_change_paid_now" : "wa_co_change_free_now") : "",
    price: paying ? priceOf(selectedAction) : "",
  });
  // A single target has no choice to name it: the header says where the change leads.
  const header = $derived.by(() => {
    const from = String(options?.current?.title || "");
    const to = String(selectedTarget?.title || "");
    // The two cards name both tariffs themselves.
    if (pair) return "";
    if (poster) return from && to ? t("wa_co_change_arrow", { from, to }) : subtitle;
    return targets.length === 1 && from && to ? t("wa_co_change_from_to", { from, to }) : subtitle;
  });

  function selectTarget(key: string) {
    const target = targets.find((item) => item.tariff_key === key) || null;
    if (!target || target.tariff_key === selectedTarget?.tariff_key) return;
    selectedTarget = target;
    selectedAction = (target.actions?.[0] as TariffChangeAction | undefined) || null;
  }

  // The other views of the choice tick in the window that draws them.
  function selectPairTarget(key: string) {
    if (key !== selectedTarget?.tariff_key) haptics.selection();
    selectTarget(key);
  }

  function actionHint(action: TariffChangeAction): string {
    if (action.mode === "recalc_days") {
      return t("wa_tariff_change_recalc_hint", { days: Number(action.remaining_days || 0) });
    }
    if (action.mode === "convert_days_to_gb") {
      return t("wa_tariff_change_convert_hint", { days: Number(action.remaining_days || 0) });
    }
    return action.kind === "payment" ? t("wa_tariff_change_payment_hint") : "";
  }

  const current = $derived(
    options?.current
      ? {
          title: String(options.current.title || ""),
          facts: tariffLimitFacts(options.current, { t }),
          premiumTitle: String(options.current.premium_title || ""),
        }
      : null
  );
  const target = $derived(
    selectedTarget
      ? {
          title: String(selectedTarget.title || ""),
          facts: tariffLimitFacts(selectedTarget, { t }),
          premiumTitle: String(selectedTarget.premium_title || ""),
        }
      : null
  );
  const kinds = $derived(
    limitKinds([options?.current, ...targets].map((tariff) => tariffLimitFacts(tariff, { t })))
  );
</script>

{#snippet state()}
  {#if !options}
    {@render loading?.()}
  {:else if !targets.length}
    <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
  {/if}
{/snippet}

{#snippet tariffPair(block: ResolvedCheckoutBlock, tone: CheckoutTone)}
  <CheckoutTariffPair
    current={currentOption && colouredTariffs([currentOption], screen, tone)[0]}
    targets={colouredTariffs(tariffOptions, screen, tone)}
    selectedKey={String(selectedTarget?.tariff_key || "")}
    show={block.show || ["description", "traffic", "devices"]}
    overflow={Boolean(block.image_overflow)}
    limits={!resolved.blocks.some((item) => item.type === "compare")}
    {lang}
    {t}
    onSelect={selectPairTarget}
  />
{/snippet}

{#snippet payment(block: ResolvedCheckoutBlock)}
  {#if block.type === "compare"}
    <CheckoutCompare
      view={block.view}
      {current}
      {target}
      {kinds}
      caption={localizedText(block.label, lang) ? "" : t("wa_co_changes_title")}
      animated={rollsValues(resolved)}
      {lang}
      {t}
    />
  {:else if block.type === "strategy" && !actions.length}
    <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
  {:else if block.type === "strategy"}
    <CheckoutStrategy
      view={block.view}
      {actions}
      selectedKey={actionKey(selectedAction)}
      keyOf={actionKey}
      titleOf={actionTitle}
      hintOf={actionHint}
      tileOf={(action) =>
        tariffChangeTile(action, {
          price: priceOf(action),
          endDate,
          t,
          lang,
        })}
      label={localizedText(block.label, lang) ||
        t(block.view === "tiles" ? "wa_co_strategy_how" : "wa_co_strategy_title")}
      caption={localizedText(block.label, lang)}
      onSelect={(action) => (selectedAction = action)}
    />
  {:else if block.type === "methods" && paying}
    {#if ["list", "row", "tiles", "strip"].includes(block.view)}
      <CheckoutMethodChoice
        methods={shownMethods}
        {selectedMethod}
        view={block.view}
        label={localizedText(block.label, lang)}
        {t}
        onSelect={selectMethod}
      />
    {:else}
      <PaymentMethodPicker
        methods={shownMethods}
        {selectedMethod}
        mode={block.view === "grid" ? "buttons" : "dropdown"}
        label={localizedText(block.label, lang)}
        {t}
        onSelect={selectMethod}
      />
    {/if}
  {:else if block.type === "summary" && selectedAction}
    <CheckoutChangePay
      action={selectedAction}
      tariff={String(selectedTarget?.title || "")}
      method={selectedMethod}
      view={block.view}
      disabled={busy || (paying && !methodSelected)}
      animated={rollsValues(resolved)}
      {t}
      onPay={proceed}
    />
  {/if}
{/snippet}

<CheckoutWindow
  {resolved}
  {device}
  {open}
  {contained}
  {onclose}
  {t}
  {lang}
  {title}
  subtitle={header}
  tariffs={tariffOptions}
  {tariffOrder}
  previousTariff={poster ? currentOption : null}
  posterNote={options?.current?.title
    ? t("wa_co_change_instead_of", { tariff: options.current.title })
    : ""}
  tariffChoice={tariffOptions.length > 1}
  selectedTariffKey={String(selectedTarget?.tariff_key || "")}
  onSelectTariff={selectTarget}
  periodCount={0}
  top={ready ? undefined : state}
  blockTypes={ready
    ? [
        "tariffs",
        "compare",
        "strategy",
        "text",
        "divider",
        ...(paying ? ["methods"] : []),
        ...(selectedAction ? ["summary"] : []),
      ]
    : []}
  barTitle={chosen.title}
  barDetail={chosen.detail}
  recap={selectedTarget ? chosen : null}
  {tariffPair}
  {payment}
  class="webapp-tariff-change-dialog"
/>
