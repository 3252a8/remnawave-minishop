<script module lang="ts">
  import { provideCheckoutWindows } from "./checkoutTemplate.svelte.js";
  import * as checkoutWindows from "./checkoutWindows.js";

  // The preview draws with the same components as the Mini App; in its own
  // chunk they are always here, so nothing is loaded on demand.
  provideCheckoutWindows(checkoutWindows);
</script>

<script lang="ts">
  import { untrack } from "svelte";
  import type { CheckoutLayout, CheckoutScenario } from "$lib/checkout/layout.js";
  import {
    localizedText,
    normalizeCheckoutLayout,
    periodBadgeIndex,
    preselectIndex,
    resolveCheckoutScenario,
    rollsValues,
    type ResolvedCheckoutBlock,
  } from "$lib/checkout/resolve.js";
  import {
    demoCheckoutPaymentMethods,
    demoTariffLooks,
    demoCheckoutPlans,
    demoTariffChangeOptions,
  } from "$lib/checkout/demoData.js";
  import {
    previewCheckoutPlans,
    previewDefaultTariff,
    previewTariffChangeOptions,
    type CheckoutPreviewTariffs,
  } from "$lib/checkout/previewTariffs.js";
  import { CheckoutAddonSliders } from "$components/patterns/webapp/index.js";
  import { readJsonScript } from "$lib/webapp/browser.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { formatCheckoutDate } from "$lib/checkout/dateText.js";
  import { checkoutEndDateText, checkoutTerm, currentEndDateText } from "$lib/checkout/endDate.js";
  import { sampleEndDate } from "$lib/checkout/sampleSubscription.js";
  import { createI18n } from "$lib/webapp/i18n.js";
  import type { ApiClient, BalanceResponse } from "$lib/webapp/publicApi.js";
  import { checkoutUnitPrice } from "$lib/webapp/checkoutUnitPrice.js";
  import {
    buildTariffCatalog,
    isStarsPaymentMethod,
    planKey,
    tariffLimitFacts,
  } from "$lib/webapp/tariffs.js";
  import type {
    CheckoutAddonDefinition,
    CheckoutAddonSelection,
    PlanView,
    TariffChangeAction,
    TariffChangeOptions,
    TariffChangeTarget,
    Translate,
  } from "$lib/webapp/types.js";
  import CheckoutPeriodOptions from "../payment-dialogs/CheckoutPeriodOptions.svelte";
  import CheckoutPaymentControls from "../payment-dialogs/CheckoutPaymentControls.svelte";
  import { checkoutPaymentPart } from "../payment-dialogs/checkoutDialogText.js";
  import { checkoutBarDetail } from "./checkoutWindowText.js";
  import { limitFactsWithSelection } from "../payment-dialogs/checkoutAddonPolicy.js";
  import { formatPromoEffectSummary } from "$lib/webapp/promoEffectSummary.js";
  import CheckoutWindow from "./CheckoutWindow.svelte";
  import TariffChangeWindow from "./TariffChangeWindow.svelte";
  import CheckoutAddonStepper from "./blocks/CheckoutAddonStepper.svelte";
  import CheckoutDelivery from "./blocks/CheckoutDelivery.svelte";
  import CheckoutTopupPreview from "./CheckoutTopupPreview.svelte";
  import { unitPluralBucket } from "$lib/webapp/plurals.js";
  import { provideCheckoutFocus, type CheckoutFocus } from "./checkoutFocus.js";
  import { buildTariffOptions, periodShortLabel, plansOfTariff } from "./checkoutTariffs.js";

  // A live preview of a template for the admin editor: real block components,
  // the shop's own tariffs (demo ones until they are loaded), no requests and
  // no payments. It draws inside its own box (the host gives it a size),
  // never on top of the page.
  let {
    layout,
    scenario = "first_purchase",
    device = "phone",
    language = "ru",
    tariffs: shopTariffs = null,
    description = "",
    focus = null,
    t: hostT,
  }: {
    layout: CheckoutLayout;
    scenario?: CheckoutScenario;
    device?: "phone" | "desktop";
    language?: string;
    /** The shop's tariff catalog; empty or missing draws the demo tariffs. */
    tariffs?: CheckoutPreviewTariffs | null;
    /** The store's subscription description; empty when it is switched off. */
    description?: string;
    /** The block to point at: the window opens its step and marks it. */
    focus?: CheckoutFocus | null;
    /** Optional translator; defaults to the page's own messages. */
    t?: Translate;
  } = $props();

  provideCheckoutFocus(() => focus);
  const i18n = createI18n({
    messages: (readJsonScript("i18n") as Record<string, unknown> | null) || {},
    defaultLang: "ru",
    getLang: () => language,
  });
  const t = $derived<Translate>(
    hostT || ((key, params, fallback) => i18n.t(key, params, fallback))
  );

  const normalized = $derived(
    normalizeCheckoutLayout(layout) || normalizeCheckoutLayout({ key: "preview" })!
  );
  // The shop's tariffs when the editor has them, worded in the preview's
  // language; the demo tariffs (with their own art) only stand in for none.
  const shopPlans = $derived(previewCheckoutPlans(shopTariffs, language));
  const shop = $derived(shopPlans.length > 0);
  const appearance = $derived(shop ? normalized.tariffs : demoTariffLooks(normalized, language));
  const previewLayout = $derived({ ...normalized, tariffs: appearance });
  // Purchase, renewal and gift buy a subscription; tariff change, add-ons
  // and balance top-ups have windows of their own.
  const resolved = $derived(resolveCheckoutScenario(previewLayout, scenario));
  const animated = $derived(rollsValues(resolved));
  const limitsShown = $derived(
    resolved.blocks.some((block) => block.type === "limits" && block.view !== "hidden")
  );

  const plans = $derived((shop ? shopPlans : demoCheckoutPlans(null, language)) as PlanView[]);
  const tariffOrder = $derived([...new Set(plans.map((plan) => String(plan.tariff_key || "")))]);
  const currency = $derived(String(plans[0]?.currency || "RUB"));
  const catalog = $derived(buildTariffCatalog(plans));
  // The customer's tariff: the shop's default one (renewed in a renewal).
  const currentKey = $derived(shop ? previewDefaultTariff(shopTariffs) : "standard");
  let chosenTariff = $state("");
  const tariffKey = $derived(
    scenario !== "renewal" && catalog.some((tariff) => tariff.key === chosenTariff)
      ? chosenTariff
      : currentKey
  );
  let selectedKey = $state<string | number>("standard:period:1");
  const paymentMethods = $derived(demoCheckoutPaymentMethods(language));
  let method = $state("cloudpayments");
  let promo = $state("");
  let balanceSource = $state<"user" | "partner" | null>(null);
  let devices = $state(0);
  const tariffPlans = $derived(plansOfTariff(plans, tariffKey));
  // Each screen preselects by its own rule; an edit of that rule (or another
  // screen) shows at once, while other edits keep the period chosen here.
  const preselectRule = $derived(resolved.preselect);
  $effect.pre(() => {
    const rule = preselectRule;
    void scenario;
    const options = untrack(() => tariffPlans);
    const index = preselectIndex(options, rule);
    if (index >= 0) selectedKey = planKey(options[index]);
  });
  const selectedPlan = $derived(
    // A choice that is not among this tariff's periods (the catalog arrived,
    // another tariff) falls back to the screen's own preselection.
    tariffPlans.find((plan) => planKey(plan) === selectedKey) ||
      tariffPlans[Math.max(0, preselectIndex(tariffPlans, preselectRule))] ||
      null
  );
  // A gift offers every subscription tariff, as the server's gift catalog does.
  const visible = $derived(
    scenario === "renewal" ? catalog.filter((tariff) => tariff.key === currentKey) : catalog
  );
  const options = $derived(buildTariffOptions(visible, plans, appearance, t, language, method));

  const DEVICE_PRICE = 60;
  const baseDevices = $derived(Number(selectedPlan?.effective_hwid_device_limit || 1));
  const addonDefinitions = $derived<Record<"devices", CheckoutAddonDefinition>>({
    devices: {
      kind: "devices",
      base_units: baseDevices,
      max_total_units: baseDevices + 3,
      options: [0, 1, 2, 3].map((extra) => ({
        extra_units: extra,
        total_units: baseDevices + extra,
        price: extra * DEVICE_PRICE,
        stars_price: Math.round((extra * DEVICE_PRICE) / 1.6),
      })),
    },
  });
  const addonSelection = $derived<CheckoutAddonSelection>({
    device_count: devices,
    regular_limit_gb: null,
    premium_limit_gb: null,
  });
  const total = $derived(Number(selectedPlan?.price || 0) + devices * DEVICE_PRICE);
  const totalStars = $derived(
    Number(selectedPlan?.stars_price || 0) + Math.round((devices * DEVICE_PRICE) / 1.6)
  );

  // The payment part is the Mini App's own: a demo promo code takes 10 % off
  // and the demo partner balance pays part of the price, as on the server.
  const PROMO_PERCENT = 10;
  let promoApplied = $state("");
  let promoStatus = $state("");
  let partnerDiscount = $state(0);
  let balanceAutoRenew = $state(true);
  const gift = $derived(scenario === "gift");
  const payPlan = $derived(
    selectedPlan ? { ...selectedPlan, price: total, stars_price: totalStars } : null
  );
  function withPromo<P extends PlanView>(plan: P | null): P | null {
    if (!plan || !promoApplied) return null;
    return {
      ...plan,
      price: Math.round(Number(plan.price || 0) * (100 - PROMO_PERCENT)) / 100,
      stars_price: Math.round((Number(plan.stars_price || 0) * (100 - PROMO_PERCENT)) / 100),
    };
  }
  const discountedPlan = $derived(withPromo(payPlan));
  const amount = $derived(Number((discountedPlan || payPlan)?.price || 0));
  const partnerEligible = $derived(amount > 0 && !(gift && method === "stars"));
  const balanceCovers = $derived(
    !gift && Boolean(balanceSource) && partnerDiscount > 0 && partnerDiscount >= amount
  );
  const partnerPrice = $derived(
    balanceSource && partnerDiscount > 0 && payPlan
      ? {
          base: formatMoney(amount, currency),
          discounted: formatMoney(Math.max(0, amount - partnerDiscount), currency),
        }
      : null
  );

  function applyPromo() {
    const code = promo.trim().toUpperCase();
    if (!code) return;
    promoApplied = code;
    promoStatus = formatPromoEffectSummary(
      { discount_percent: PROMO_PERCENT },
      { t, termUnitLabel: () => "" }
    );
  }
  function clearPromo() {
    promo = "";
    promoApplied = "";
    promoStatus = "";
  }
  function setPromo(value: string) {
    promo = value;
    if (value.trim().toUpperCase() !== promoApplied) {
      promoApplied = "";
      promoStatus = "";
    }
  }
  // The demo cabinet's balances: a personal one and a partner one, both able
  // to renew the subscription.
  const balance = $derived({
    ok: true,
    currency,
    currency_scale: 2,
    recurring_enabled: true,
    sources: [
      { id: "user", available: true, amount_minor: 18000, recurring_available: true },
      { id: "partner", available: true, amount_minor: 36200, recurring_available: true },
    ],
  } as unknown as BalanceResponse);

  function selectTariff(key: string) {
    chosenTariff = key;
    const next = plansOfTariff(plans, key);
    const same = next.find((plan) => plan.months === selectedPlan?.months);
    selectedKey = planKey(same || next[0]);
  }

  // The demo plans carry Russian period names; the preview names them in its language.
  function periodTitle(plan: PlanView): string {
    const months = Number(plan.months || 0);
    if (months > 0 && months % 12 !== 0) {
      return `${months} ${t(`wa_sub_term_month_${unitPluralBucket(months, language)}`)}`;
    }
    return periodShortLabel(plan, t, language);
  }

  function periodOption(plan: PlanView) {
    const checkoutPlan = {
      ...plan,
      price: Number(plan.price || 0) + devices * DEVICE_PRICE,
      stars_price: Number(plan.stars_price || 0) + Math.round((devices * DEVICE_PRICE) / 1.6),
    };
    const discounted = withPromo(checkoutPlan);
    // As in the Mini App, every period names its price per month, with add-ons and the promo code.
    const stars = isStarsPaymentMethod(method);
    return {
      key: planKey(plan),
      plan,
      title: periodTitle(plan),
      subtitle: "",
      checkoutPlan,
      promoPlans: discounted ? { base: checkoutPlan, discounted } : null,
      unitPricePlan: checkoutUnitPrice(discounted || checkoutPlan, plan, false, stars),
      unitPriceSuffix: t("wa_per_month_label"),
    };
  }

  // Tariff change: from the shop's default tariff to its other ones (the
  // demo's when the shop has fewer than two).
  const shopChange = $derived(shop ? previewTariffChangeOptions(shopTariffs, language) : null);
  const changeOptions = $derived(
    (shopChange || demoTariffChangeOptions(language)) as unknown as TariffChangeOptions
  );
  let changeTarget = $state<TariffChangeTarget | null>(null);
  let changeAction = $state<TariffChangeAction | null>(null);
  let changeOf: "shop" | "demo" | "" = "";
  // New targets: in another language the chosen target and strategy are kept by
  // key. The shop's catalog arriving after the demo starts from its first target:
  // a demo tariff with the same key is nobody's choice.
  $effect.pre(() => {
    const targets = (changeOptions.targets || []) as TariffChangeTarget[];
    const source = shopChange ? "shop" : "demo";
    untrack(() => {
      const kept =
        source === changeOf && targets.find((item) => item.tariff_key === changeTarget?.tariff_key);
      const target = kept || targets[0] || null;
      changeOf = source;
      const actions = (target?.actions || []) as TariffChangeAction[];
      changeAction = actions.find((item) => item.mode === changeAction?.mode) || actions[0] || null;
      changeTarget = target;
    });
  });
  const noop = () => {};
  // The renewal demo extends a subscription that still has some days.
  const sampleEnd = sampleEndDate();
  const previewSubscription = $derived(
    scenario === "renewal" ? { active: true, end_date: sampleEnd.toISOString() } : null
  );
  // A gift starts when the recipient activates it: no end date to show.
  const endText = $derived(
    scenario === "gift" ? "" : checkoutEndDateText(selectedPlan, previewSubscription)
  );
  let giftByEmail = $state(false);
  let giftEmail = $state("");
  let giftShowSender = $state(false);
  // Each window keeps its own title, as in the Mini App.
  const titles = $derived.by(() => {
    if (scenario === "renewal") return { title: t("wa_co_title_renewal"), subtitle: "" };
    if (scenario === "gift") {
      return { title: t("wa_gift_buy_title"), subtitle: t("wa_gift_purchase_description") };
    }
    return { title: t("wa_tariffs_title"), subtitle: t("wa_tariffs_choose") };
  });
  const recap = $derived(
    selectedPlan
      ? {
          title: [String(selectedPlan.tariff_name || ""), periodTitle(selectedPlan)]
            .filter(Boolean)
            .join(" · "),
          detail: "",
          price: formatMoney(amount, currency),
        }
      : null
  );

  // Real device widths: the window is laid out as a phone (390 px) or a
  // desktop (1280 px) would lay it out and scaled to fill the width of the
  // box the editor gives it. The emulated screen takes the box's proportions,
  // so the window always reaches the frame's edges; a box too flat for a
  // device keeps a minimum height and is centred instead. A box wider than the
  // desktop is a wider desktop: nothing is ever drawn larger than it is.
  const SCREENS = {
    phone: { width: 390, minHeight: 560 },
    desktop: { width: 1280, minHeight: 560 },
  };
  let boxWidth = $state(0);
  let boxHeight = $state(0);
  const fit = $derived.by(() => {
    const { width: least, minHeight } = SCREENS[device];
    if (!boxWidth || !boxHeight) return { width: least, height: minHeight, scale: 1, x: 0 };
    const width = device === "desktop" ? Math.max(least, boxWidth) : least;
    let scale = Math.min(1, boxWidth / width);
    if (boxHeight / scale < minHeight) scale = boxHeight / minHeight;
    return {
      width,
      height: boxHeight / scale,
      scale,
      x: Math.max(0, (boxWidth - width * scale) / 2),
    };
  });
  // The preview never talks to the server.
  const previewApi: ApiClient["api"] = () => Promise.reject(new Error("preview"));
</script>

{#snippet periods(block: ResolvedCheckoutBlock)}
  <CheckoutPeriodOptions
    view={block.view}
    badgeIndex={periodBadgeIndex(tariffPlans, block.badge)}
    perMonth={block.per_month ?? true}
    wholeUnits
    untilText={endText}
    skipSingle={resolved.skip_single_choice}
    lang={language}
    caption={localizedText(block.label, language)}
    {method}
    options={tariffPlans.map(periodOption)}
    selectedKey={planKey(selectedPlan)}
    {animated}
    onSelect={(plan) => (selectedKey = planKey(plan))}
    {t}
  />
{/snippet}

{#snippet addons(block: ResolvedCheckoutBlock)}
  {#if block.view === "stepper"}
    <CheckoutAddonStepper
      addons={addonDefinitions}
      selection={addonSelection}
      {currency}
      {method}
      {t}
      onChange={(_kind, value) => (devices = value)}
    />
  {:else}
    <!-- The sliders take it once, when they appear: the switch must show here at once. -->
    {#key block.expanded}
      <CheckoutAddonSliders
        addons={addonDefinitions}
        selection={addonSelection}
        plan={selectedPlan}
        tariffTitle={String(selectedPlan?.tariff_name || "")}
        {method}
        {currency}
        animateValues={animated}
        expandedByDefault={Boolean(block.expanded)}
        showSummary={!limitsShown}
        {t}
        onChange={(_kind, value) => (devices = value)}
      />
    {/key}
  {/if}
{/snippet}

{#snippet payment(block: ResolvedCheckoutBlock)}
  {#if block.type === "delivery"}
    <CheckoutDelivery
      view={block.view}
      emailAvailable
      bind:byEmail={giftByEmail}
      bind:email={giftEmail}
      emailId="checkout-preview-gift-email"
      bind:showSender={giftShowSender}
      senderName={t("wa_gift_show_sender_sample")}
      note={t("wa_gift_purchase_note")}
      label={localizedText(block.label, language)}
      {t}
    />
  {:else}{@render paymentControls(block)}{/if}
{/snippet}

{#snippet paymentControls(block: ResolvedCheckoutBlock)}
  <CheckoutPaymentControls
    part={checkoutPaymentPart(block)}
    methodsView={block.type === "methods" ? block.view : ""}
    methodsLabel={block.type === "methods" ? localizedText(block.label, language) : ""}
    promoView={block.type === "promo" ? block.view : "field"}
    balanceView={block.type === "balance" ? block.view : "checkbox"}
    api={previewApi}
    paymentModalOpen
    partnerAmount={amount}
    partnerCurrency={currency}
    {partnerEligible}
    prefetchedBalance={balance}
    balancePreloadComplete
    balanceRecurringEligible={!gift}
    bind:balanceAutoRenew
    bind:balanceSource
    bind:partnerBalanceDiscount={partnerDiscount}
    hasMethods
    balanceFullyCovers={balanceCovers}
    {paymentMethods}
    selectedMethod={method}
    effectiveMethod={balanceCovers ? "balance" : method}
    selectPaymentMethod={(id) => (method = id)}
    showCheckoutPromo
    checkoutPromoInput={promo}
    checkoutPromoAppliedCode={promoApplied}
    checkoutPromoStatus={promoStatus}
    applyCheckoutPromo={applyPromo}
    clearCheckoutPromo={clearPromo}
    setCheckoutPromoInput={setPromo}
    createPayment={noop}
    action={gift ? "gift" : scenario === "renewal" ? "renew" : "pay"}
    {partnerPrice}
    promoPrice={payPlan && discountedPlan ? { base: payPlan, discounted: discountedPlan } : null}
    selectedPlan={payPlan}
    quotedPlan={payPlan}
    {animated}
    {t}
  />
{/snippet}

<div
  class="checkout-layout-preview"
  data-layout={normalized.key}
  data-scenario={scenario}
  data-device={device}
  lang={language}
  bind:clientWidth={boxWidth}
  bind:clientHeight={boxHeight}
>
  <div
    class="checkout-layout-preview-stage"
    style:width={`${fit.width}px`}
    style:height={`${fit.height}px`}
    style:transform={`translate(${fit.x}px, 0) scale(${fit.scale})`}
  >
    {#if scenario === "tariff_change"}
      <TariffChangeWindow
        layout={previewLayout}
        open
        contained
        {device}
        options={changeOptions}
        endDate={formatCheckoutDate(sampleEnd)}
        {tariffOrder}
        bind:selectedTarget={changeTarget}
        bind:selectedAction={changeAction}
        methods={paymentMethods}
        selectedMethod={method}
        methodSelected
        title={t("wa_change_tariff")}
        subtitle={t("wa_co_change_now", { tariff: String(changeOptions.current?.title || "") })}
        {t}
        lang={language}
        actionTitle={(action) => String(action?.title || "")}
        onSelectMethod={(id) => (method = id)}
        onContinue={noop}
        onclose={noop}
      />
    {:else if scenario === "addon" || scenario === "balance_topup"}
      <CheckoutTopupPreview
        layout={previewLayout}
        {scenario}
        {device}
        {language}
        tariffs={shop ? shopTariffs : null}
        tariffKey={currentKey}
        {currency}
        {t}
      />
    {:else}
      <CheckoutWindow
        {resolved}
        {device}
        open
        contained
        onclose={noop}
        {t}
        lang={language}
        title={titles.title}
        subtitle={titles.subtitle}
        note={description}
        tariffName={String(selectedPlan?.tariff_name || "")}
        validUntil={endText}
        currentUntil={currentEndDateText(previewSubscription)}
        currentTerm={scenario === "renewal"
          ? checkoutTerm(selectedPlan, previewSubscription, null, new Date(), tariffPlans)
          : undefined}
        tariffs={options}
        {tariffOrder}
        tariffChoice={scenario !== "renewal"}
        selectedTariffKey={tariffKey}
        onSelectTariff={selectTariff}
        limitFacts={limitFactsWithSelection(
          tariffLimitFacts(selectedPlan, { t }),
          addonDefinitions,
          addonSelection
        )}
        limitsTitle={String(selectedPlan?.tariff_name || "")}
        periodCount={tariffPlans.length}
        hasAddons={resolved.blocks.some((block) => block.type === "addons")}
        {periods}
        {addons}
        {recap}
        barDetail={checkoutBarDetail(selectedPlan, gift, endText, t)}
        {payment}
      />
    {/if}
  </div>
</div>

<style>
  .checkout-layout-preview {
    position: relative;
    width: 100%;
    height: 100%;
    min-height: 480px;
    overflow: hidden;
    isolation: isolate;
    background: var(--bg);
    contain: layout paint;
  }
  /* The window is laid out at the real device size and scaled to the box. */
  .checkout-layout-preview-stage {
    position: absolute;
    top: 0;
    left: 0;
    overflow: hidden;
    transform-origin: 0 0;
  }
</style>
