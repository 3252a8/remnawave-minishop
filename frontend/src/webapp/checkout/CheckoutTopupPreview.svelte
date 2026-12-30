<script lang="ts">
  import type { CheckoutLayout } from "$lib/checkout/layout.js";
  import {
    localizedText,
    resolveCheckoutScenario,
    rollsValues,
    type CheckoutDevice,
    type ResolvedCheckoutBlock,
  } from "$lib/checkout/resolve.js";
  import {
    DEMO_CHECKOUT_TARIFFS,
    demoCheckoutPaymentMethods,
    demoTariffName,
  } from "$lib/checkout/demoData.js";
  import {
    previewCheckoutPlans,
    previewDevicePackages,
    previewTariffName,
    type CheckoutPreviewTariffs,
  } from "$lib/checkout/previewTariffs.js";
  import { sampleEndText } from "$lib/checkout/sampleSubscription.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { unitPluralBucket } from "$lib/webapp/plurals.js";
  import type { ApiClient, BalanceResponse } from "$lib/webapp/publicApi.js";
  import { planKey } from "$lib/webapp/tariffs.js";
  import type { BalanceView, PaymentMethodView, PlanView, Translate } from "$lib/webapp/types.js";
  import BalanceTopupDialog from "../payment-dialogs/BalanceTopupDialog.svelte";
  import TopupPaymentControls from "../payment-dialogs/TopupPaymentControls.svelte";
  import { checkoutPaymentPart } from "../payment-dialogs/checkoutDialogText.js";
  import AddonPurchaseDialog from "../payment-dialogs/AddonPurchaseDialog.svelte";

  // Editor preview of the add-on purchase and balance top-up windows: the
  // very components the Mini App draws, with demo data and no payments.
  let {
    layout,
    scenario,
    device,
    language,
    tariffs = null,
    tariffKey = "standard",
    currency = "RUB",
    t,
  }: {
    layout: CheckoutLayout;
    scenario: "addon" | "balance_topup";
    device: CheckoutDevice;
    language: string;
    /** The shop's tariffs: the customer's tariff names the packages and sells its own. */
    tariffs?: CheckoutPreviewTariffs | null;
    tariffKey?: string;
    currency?: string;
    t: Translate;
  } = $props();

  const methods = $derived(demoCheckoutPaymentMethods(language) as unknown as PaymentMethodView[]);
  const previewApi: ApiClient["api"] = () => Promise.reject(new Error("preview"));
  const noop = () => {};
  const partnerBalance = $derived({
    ok: true,
    currency,
    currency_scale: 2,
    recurring_enabled: false,
    sources: [{ id: "partner", available: true, amount_minor: 36200, recurring_available: false }],
  } as unknown as BalanceResponse);

  // The customer's tariff and its device packages; the demo store's when the
  // shop's catalog is not there or the tariff sells none.
  const DEMO_PACKAGES = [
    { count: 1, price: 120, bonus: 15 },
    { count: 3, price: 290, bonus: 45 },
  ];
  const tariffName = $derived(
    previewTariffName(tariffs, tariffKey, language) || demoTariffName("standard", language)
  );
  // What the customer's tariff includes: the purchase adds to it.
  const tariffDevices = $derived(
    tariffs
      ? previewCheckoutPlans(tariffs, language).find((plan) => plan.tariff_key === tariffKey)
          ?.effective_hwid_device_limit
      : DEMO_CHECKOUT_TARIFFS.find((tariff) => tariff.key === tariffKey)?.devices
  );
  const packages = $derived.by(() => {
    const own = previewDevicePackages(tariffs, tariffKey);
    return (own.length ? own : DEMO_PACKAGES).map(({ count, price, bonus }) => ({
      id: `hwid:${count}`,
      sale_mode: "hwid_devices",
      device_count: count,
      price,
      currency,
      traffic_bonus_gb: bonus,
      valid_until_text: sampleEndText(),
    })) as PlanView[];
  });
  let chosenPackage = $state("");
  const selectedPackage = $derived(
    packages.find((plan) => plan.id === chosenPackage) || packages[0] || null
  );
  let selectedMethod = $state("cloudpayments");
  let balanceSource = $state<"user" | "partner" | null>(null);
  let partnerDiscount = $state(0);
  let daysSelected = $state(false);
  let promo = $state("");

  const topupBalance = $derived({
    amount: 1250,
    currency,
    currency_scale: 2,
    topup_min_amount: 100,
    topup_max_amount: 50000,
    topup_presets: [300, 500, 1000, 2000],
  } as unknown as BalanceView);

  function title(plan: PlanView): string {
    const count = Number(plan.device_count || 0);
    return t(`wa_hwid_devices_package_${unitPluralBucket(count, language)}`, { count });
  }

  function packageOf(plan: PlanView) {
    return {
      key: String(planKey(plan)),
      title: title(plan),
      value: `+${Number(plan.device_count || 0)}`,
      hint: t("wa_hwid_devices_active_until", { date: String(plan.valid_until_text || "") }),
      bonus:
        Number(plan.traffic_bonus_gb || 0) > 0
          ? t("wa_hwid_devices_traffic_bonus", { gb: Number(plan.traffic_bonus_gb) })
          : "",
      price: formatMoney(plan.price, currency),
      basePrice: "",
      until: String(plan.valid_until_text || ""),
    };
  }
</script>

{#snippet controls(block: ResolvedCheckoutBlock | null)}
  <TopupPaymentControls
    part={checkoutPaymentPart(block)}
    view={block?.view || ""}
    methodsLabel={block?.type === "methods" ? localizedText(block.label, language) : ""}
    api={previewApi}
    open
    plan={selectedPackage}
    prefetchedBalance={partnerBalance}
    {methods}
    bind:selectedMethod
    currentLang={language}
    {t}
    devices
    createPayment={noop}
    priceLabel={formatMoney(selectedPackage?.price, currency)}
    animated={rollsValues(resolveCheckoutScenario(layout, "addon"))}
    promo={{
      visible: true,
      input: promo,
      code: "",
      isError: false,
      status: "",
      apply: noop,
      clear: () => (promo = ""),
      change: (value: string) => (promo = value),
    }}
    partnerAmount={Number(selectedPackage?.price || 0)}
    partnerCurrency={currency}
    partnerEligible
    bind:balanceSource
    bind:partnerDiscount
    bind:daysSelected
  />
{/snippet}

{#snippet optionContent(plan: PlanView)}
  {title(plan)}
{/snippet}

{#if scenario === "balance_topup"}
  <BalanceTopupDialog
    api={previewApi}
    open
    balance={topupBalance}
    {methods}
    {layout}
    {device}
    contained
    demo
    currentLang={language}
    {t}
  />
{:else}
  <AddonPurchaseDialog
    open
    title={t("wa_buy_hwid_devices")}
    description={t("wa_device_topup_for_tariff", { tariff: tariffName })}
    onclose={noop}
    className="webapp-device-topup-dialog"
    {layout}
    {device}
    contained
    lang={language}
    loading={false}
    emptyText={t("wa_no_hwid_device_options")}
    plans={packages}
    selectedPlan={selectedPackage}
    onSelectPlan={(plan) => (chosenPackage = String(plan.id || ""))}
    packageLabel={t("wa_co_addon_devices")}
    {packageOf}
    {tariffKey}
    {tariffName}
    limit={tariffDevices ? { kind: "devices", units: tariffDevices } : null}
    {optionContent}
    {controls}
    {t}
  />
{/if}
