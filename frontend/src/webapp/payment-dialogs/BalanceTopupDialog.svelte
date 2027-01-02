<script module lang="ts">
  import { isUnsafeAppUrl } from "$lib/webapp/appLinks.js";
  import { createPaymentPolling, startCheckoutPolling } from "$lib/webapp/paymentPolling.js";
  import type { PaymentStatusResponse } from "$lib/webapp/publicApi.js";
  import { isQaPaymentUrl } from "$lib/webapp/qaPayment.js";
  import { paymentOutcome } from "$lib/paymentStatus.js";
  import { asWebappRecord } from "$lib/webapp/types.js";
  import type { OpenLinkAction, Translate, WebappRecord } from "$lib/webapp/types.js";

  export type BalanceTopupFlowDeps = {
    fetchPaymentStatus: (paymentId: string) => Promise<PaymentStatusResponse>;
    t: Translate;
    openExternalLink: OpenLinkAction;
    openQaPaymentLink: (url: string) => void;
    loadData: () => Promise<unknown> | unknown;
    showToast: (message: string) => void;
    onClearPending: () => void;
    onNotice: (message: string) => void;
    onError: (message: string) => void;
    onClose: () => void;
  };

  export function createBalanceTopupPaymentFlow(deps: BalanceTopupFlowDeps) {
    const polling = createPaymentPolling();
    let activeCheck: ReturnType<typeof polling> | null = null;
    let stopPaymentPolling: (() => void) | undefined;
    let generation = 0;

    function stop(): void {
      generation += 1;
      stopPaymentPolling?.();
      stopPaymentPolling = undefined;
      activeCheck = null;
    }

    function destroy(): void {
      stop();
      polling.reset();
    }

    function isPolling(): boolean {
      return Boolean(activeCheck?.checkout);
    }

    function openPaymentLink(url: string): void {
      if (isQaPaymentUrl(url)) deps.openQaPaymentLink(url);
      else deps.openExternalLink(url, "payment");
    }

    async function safeRefresh(): Promise<void> {
      try {
        await deps.loadData();
      } catch (_error) {
        void _error;
      }
    }

    async function finishSuccess(): Promise<void> {
      stop();
      const token = generation;
      deps.onClearPending();
      deps.showToast(deps.t("wa_payment_success", {}, "Payment successful"));
      await safeRefresh();
      if (generation === token) deps.onClose();
    }

    function startPolling(paymentId: string): void {
      if (!paymentId) return;
      stop();
      const check = polling(paymentId);
      if (check.succeeded) return;
      activeCheck = check;
      stopPaymentPolling = startCheckoutPolling(
        check,
        () => deps.fetchPaymentStatus(paymentId),
        async (status) => {
          if (!status?.ok) return false;
          const outcome = paymentOutcome(asWebappRecord(status));
          if (outcome === "fulfilled") {
            check.succeeded = true;
            await finishSuccess();
            return true;
          }
          if (outcome === "review") {
            stop();
            deps.onClearPending();
            deps.onNotice(deps.t("wa_payment_pending_review"));
            await safeRefresh();
            return true;
          }
          if (outcome === "finalizing") {
            deps.onClearPending();
            deps.onNotice(deps.t("wa_payment_pending_finalization"));
            return false;
          }
          if (outcome === "failed") {
            stop();
            deps.onClearPending();
            deps.onNotice("");
            deps.onError(deps.t("wa_balance_topup_failed"));
            return true;
          }
          return false;
        }
      );
    }

    async function handleResponse(
      response: WebappRecord,
      onPending: (url: string, paymentId: string) => void
    ): Promise<void> {
      const outcome = paymentOutcome(response);
      const rawId = response.payment_id;
      const paymentId =
        typeof rawId === "number" || typeof rawId === "string" ? String(rawId).trim() : "";

      if (outcome === "review") {
        stop();
        deps.onClearPending();
        deps.onNotice(deps.t("wa_payment_pending_review"));
        await safeRefresh();
        return;
      }
      if (outcome === "finalizing") {
        deps.onClearPending();
        deps.onNotice(deps.t("wa_payment_pending_finalization"));
        startPolling(paymentId);
        return;
      }
      if (outcome === "fulfilled") {
        if (paymentId) polling(paymentId).succeeded = true;
        await finishSuccess();
        return;
      }
      const paymentUrl = String(
        response.payment_url || response.confirmation_url || response.url || ""
      ).trim();
      if (outcome !== "pending" || isUnsafeAppUrl(paymentUrl)) {
        throw new Error("balance_topup_failed");
      }
      // Telegram can ignore an asynchronous openLink without reporting an error.
      // Keep the original URL available for a direct tap without another POST.
      onPending(paymentUrl, paymentId);
      openPaymentLink(paymentUrl);
      startPolling(paymentId);
    }

    return {
      handleResponse,
      isPolling,
      openPaymentLink,
      startPolling,
      stop,
      destroy,
    };
  }
</script>

<script lang="ts">
  import { onDestroy, untrack } from "svelte";
  import { createCheckoutPaymentFallback } from "$lib/webapp/checkoutPaymentFallback.svelte.js";
  import { paymentProviderUnavailable } from "$lib/webapp/paymentFallback.js";
  import { billingErrorMessage } from "$lib/webapp/billingActions.js";
  import { methodsForPlan, methodSelectable } from "$lib/webapp/tariffs.js";
  import CheckoutPaymentFallback from "./CheckoutPaymentFallback.svelte";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { createCheckoutHaptics } from "$lib/appearance/haptics.js";
  import type { CheckoutLayout } from "$lib/checkout/layout.js";
  import type { CheckoutDevice, ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
  import type { CheckoutFrame } from "../parts/checkoutFrame.js";
  import {
    activeCheckoutLayout,
    checkoutWindows,
    createCheckoutOpening,
  } from "../checkout/checkoutTemplate.svelte.js";
  import { withoutRepeats } from "../checkout/uniqueKeys.js";
  import { ExternalLink, LockKeyhole, WalletCards } from "$components/ui/icons.js";
  import {
    EmptyCard,
    PaymentMethodPicker,
    StatusMessage,
  } from "$components/patterns/webapp/index.js";
  import AnimatedNumber from "$components/patterns/webapp/AnimatedNumber.svelte";
  import type { BalanceView, PaymentMethodView } from "$lib/webapp/types.js";
  import { buildPaymentStatusPath, type ApiClient } from "$lib/webapp/publicApi.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { availableBalanceTopupMethods, decimalTopupAmount } from "$lib/webapp/balanceUiPolicy.js";

  let {
    api,
    open = $bindable(false),
    balance = {} as BalanceView,
    methods = [],
    paymentMethodsDisplayMode = "dropdown",
    openExternalLink = () => {},
    openQaPaymentLink = (url: string) => window.location.assign(url),
    loadData = () => {},
    showToast = () => {},
    t = (key) => key,
    currentLang = "ru",
    layout,
    device,
    contained = false,
    demo = false,
  }: {
    api: ApiClient["api"];
    open?: boolean;
    balance?: BalanceView;
    methods?: PaymentMethodView[];
    paymentMethodsDisplayMode?: "dropdown" | "buttons" | string;
    openExternalLink?: OpenLinkAction;
    openQaPaymentLink?: (url: string) => void;
    loadData?: () => Promise<unknown> | unknown;
    showToast?: (message: string) => void;
    t?: Translate;
    currentLang?: string;
    /** The template to draw with; by default the active one. */
    layout?: CheckoutLayout | null;
    device?: CheckoutDevice;
    /** Editor preview: draw inside the host box and never create a payment. */
    contained?: boolean;
    demo?: boolean;
  } = $props();
  // A checkout template draws this window from its blocks; "classic" (or
  // none) keeps today's dialog, with the template's frame only.
  const windows = $derived(checkoutWindows());
  const opening = createCheckoutOpening(() => open);
  const checkoutFrame = $derived(layout === undefined ? activeCheckoutLayout() : layout);
  // This screen's own settings: the template's top-up screen, not its purchase.
  const screen = $derived(
    checkoutFrame && windows
      ? windows.resolveCheckoutScenario(checkoutFrame, "balance_topup")
      : null
  );
  const templated = $derived(
    screen && !windows?.isClassicCheckoutLayout(checkoutFrame) ? screen : null
  );
  const rolls = $derived(Boolean(windows?.rollsValues(templated)));
  // The big amount says what the description would: how much and what it leads to.
  const heroAmount = $derived(
    templated?.blocks.some((block) => block.type === "amount" && block.view === "hero")
  );
  const stripAmount = $derived(
    templated?.blocks.some((block) => block.type === "amount" && block.view === "strip")
  );
  // Only a templated window ticks and taps; the preview (contained) stays silent.
  const haptics = createCheckoutHaptics(() => (contained ? "off" : templated?.haptics));

  const MANUAL_AMOUNT_DEBOUNCE_MS = 180;

  let amount = $state("0");
  let selectedMethod = $state("");
  let busy = $state(false);
  let error = $state("");
  let notice = $state("");
  let buttonAnimatedAmount = $state(0);
  let inputAnimatedAmount = $state(0);
  let inputAnimationVisible = $state(false);
  let manualAmountTimer: number | undefined;

  const availableMethods = $derived(availableBalanceTopupMethods(methods));
  const minimum = $derived(Number(balance.topup_min_amount || 0));
  const maximum = $derived(Number(balance.topup_max_amount || 0));
  const presets = $derived(
    withoutRepeats(
      (Array.isArray(balance.topup_presets) ? balance.topup_presets : [])
        .map(Number)
        .filter((value) => Number.isFinite(value) && value >= minimum && value <= maximum),
      Number
    )
  );
  const parsedAmount = $derived(decimalTopupAmount(amount, Number(balance.currency_scale || 0)));
  const numericAmount = $derived(parsedAmount ?? 0);
  // A new selection (including a reopened dialog) invalidates any late response.
  const selection = $derived(
    open ? { amount: numericAmount, method: selectedMethod, currency: balance.currency } : null
  );
  let pending = $state.raw<{
    selection: typeof selection;
    url: string;
    paymentId: string;
  } | null>(null);
  const pendingUrl = $derived(pending?.selection === selection ? pending.url : "");
  const paymentFlow = createBalanceTopupPaymentFlow({
    fetchPaymentStatus: (paymentId) => api(buildPaymentStatusPath(paymentId)),
    t: (...args) => t(...args),
    openExternalLink: (...args) => openExternalLink(...args),
    openQaPaymentLink: (url) => openQaPaymentLink(url),
    loadData: () => loadData(),
    showToast: (message) => showToast(message),
    onClearPending: () => {
      pending = null;
    },
    onNotice: (message) => {
      if (open) notice = message;
    },
    onError: (message) => {
      if (open) error = message;
    },
    onClose: () => {
      open = false;
    },
  });
  const paymentMethods = $derived(
    methodsForPlan(availableMethods, {
      price: numericAmount,
      currency: String(balance.currency || ""),
    })
  );
  // A method is chosen by its id, so a copy of one offers nothing new.
  const shownMethods = $derived(withoutRepeats(paymentMethods, (item) => item.id));
  const paymentFallback = createCheckoutPaymentFallback(
    () => open,
    () => `${numericAmount}:${balance.currency}`
  );
  const valid = $derived(
    parsedAmount !== null &&
      numericAmount >= minimum &&
      numericAmount <= maximum &&
      methodSelectable(paymentMethods, selectedMethod) &&
      !busy &&
      !notice
  );
  const currencySymbol = $derived(
    String(balance.currency || "")
      .trim()
      .toUpperCase() === "RUB"
      ? "₽"
      : balance.currency
  );
  const animatedNumberFormat = $derived({
    maximumFractionDigits: Math.max(0, Number(balance.currency_scale || 0)),
  });

  function selectMethod(methodId: string): void {
    if (methodId !== selectedMethod) haptics.selection();
    selectedMethod = methodId;
    error = "";
  }

  function selectPreset(value: number): void {
    if (value !== parsedAmount) haptics.selection();
    window.clearTimeout(manualAmountTimer);
    amount = String(value);
    buttonAnimatedAmount = value;
    inputAnimatedAmount = value;
    inputAnimationVisible = true;
    error = "";
  }

  function stopInputAnimation(): void {
    inputAnimationVisible = false;
  }

  function handleManualAmountInput(event: Event): void {
    setManualAmount((event.currentTarget as HTMLInputElement).value);
  }

  function setManualAmount(value: string): void {
    stopInputAnimation();
    window.clearTimeout(manualAmountTimer);
    amount = value;
    const nextValue = decimalTopupAmount(amount, Number(balance.currency_scale || 0));
    const safeValue = nextValue ?? 0;
    manualAmountTimer = window.setTimeout(() => {
      buttonAnimatedAmount = safeValue;
      manualAmountTimer = undefined;
    }, MANUAL_AMOUNT_DEBOUNCE_MS);
    error = amount && nextValue === null ? t("wa_balance_topup_invalid_amount") : "";
  }

  async function submit(): Promise<void> {
    const attempt = selection;
    if (!attempt || !valid || demo) return;
    haptics.impact();
    if (pendingUrl) {
      paymentFlow.openPaymentLink(pendingUrl);
      if (pending?.selection === attempt && pending.paymentId && !paymentFlow.isPolling()) {
        paymentFlow.startPolling(pending.paymentId);
      }
      return;
    }
    const reportUnavailable = paymentFallback.onUnavailable();
    const { method, amount } = attempt;
    paymentFlow.stop();
    busy = true;
    error = "";
    try {
      const response = asWebappRecord(
        await api("/balance/topup", {
          method: "POST",
          body: JSON.stringify({ method, amount }),
        })
      );
      if (attempt !== selection) return;
      if (response.ok !== true) throw response;
      await paymentFlow.handleResponse(response, (url, paymentId) => {
        if (attempt === selection) pending = { selection: attempt, url, paymentId };
      });
    } catch (cause) {
      if (attempt !== selection) return;
      if (paymentProviderUnavailable(cause)) {
        reportUnavailable(method);
        return;
      }
      // Known codes get their own message; anything else, including transport errors and
      // the server's English sentences, gets the translated top-up failure.
      error = billingErrorMessage(cause, t, "wa_balance_topup_failed");
    } finally {
      busy = false;
    }
  }

  $effect(() => {
    if (!open) {
      window.clearTimeout(manualAmountTimer);
      stopInputAnimation();
      return;
    }
    const initialAmount = presets[0] || minimum || 0;
    amount = String(initialAmount);
    buttonAnimatedAmount = initialAmount;
    inputAnimatedAmount = initialAmount;
    inputAnimationVisible = false;
    const initialMethods = availableMethods;
    selectedMethod = untrack(() =>
      String(
        initialMethods.find((method) => method.id === selectedMethod)?.id ||
          initialMethods[0]?.id ||
          ""
      )
    );
    error = "";
  });

  $effect(() => {
    if (!open) {
      paymentFlow.stop();
      notice = "";
      pending = null;
    }
  });

  onDestroy(() => {
    window.clearTimeout(manualAmountTimer);
    paymentFlow.destroy();
  });
</script>

{#snippet amountBlock(view: string)}
  {#if !windows}
    <!-- Drawn by a templated window only. -->
  {:else if view === "strip"}
    <windows.CheckoutTopupStrip
      value={amount}
      selected={parsedAmount}
      {presets}
      {minimum}
      {maximum}
      currency={String(balance.currency || "")}
      disabled={busy}
      {error}
      {t}
      onInput={setManualAmount}
      onPreset={selectPreset}
    />
  {:else if view === "hero"}
    <windows.CheckoutTopupHero
      balance={Number(balance.amount || 0)}
      value={amount}
      selected={parsedAmount}
      settled={buttonAnimatedAmount}
      {presets}
      {minimum}
      {maximum}
      currency={String(balance.currency || "")}
      rolling={inputAnimationVisible}
      animated={rolls}
      disabled={busy}
      {error}
      {t}
      onInput={setManualAmount}
      onFocus={stopInputAnimation}
      onPreset={selectPreset}
    />
  {:else}
    <windows.CheckoutTopupAmount
      balance={Number(balance.amount || 0)}
      value={amount}
      selected={parsedAmount}
      {presets}
      {minimum}
      {maximum}
      currency={String(balance.currency || "")}
      disabled={busy}
      {error}
      {t}
      onInput={setManualAmount}
      onPreset={selectPreset}
    />
  {/if}
{/snippet}

{#snippet amountSum()}
  {#if windows}
    <windows.CheckoutTopupSum
      balance={Number(balance.amount || 0)}
      amount={valid || numericAmount >= minimum ? buttonAnimatedAmount : numericAmount}
      payable={parsedAmount !== null && numericAmount >= minimum && numericAmount <= maximum}
      currency={String(balance.currency || "")}
      animated={rolls}
      {t}
    />
  {/if}
{/snippet}

{#snippet paymentBlock(block: ResolvedCheckoutBlock, frame: CheckoutFrame)}
  {#if block.type === "amount"}
    {@render amountBlock(block.view)}
  {:else if block.type === "methods" && !availableMethods.length}
    <EmptyCard>{t("wa_payment_methods_not_configured")}</EmptyCard>
  {:else if block.type === "methods"}
    <CheckoutPaymentFallback
      methods={paymentMethods}
      failedMethods={paymentFallback.failedMethods}
      {selectedMethod}
      disabled={busy}
      onSelect={selectMethod}
      {t}
    />
    {#if windows && ["list", "row", "tiles", "strip"].includes(block.view)}
      <windows.CheckoutMethodChoice
        methods={shownMethods}
        {selectedMethod}
        view={block.view}
        label={windows.localizedText(block.label, currentLang)}
        disabled={busy}
        {t}
        onSelect={selectMethod}
      />
    {:else}
      <PaymentMethodPicker
        methods={shownMethods}
        {selectedMethod}
        mode={block.view === "grid" ? "buttons" : "dropdown"}
        label={windows?.localizedText(block.label, currentLang)}
        {t}
        onSelect={selectMethod}
      />
    {/if}
  {:else if block.type === "summary"}
    {#if notice}<StatusMessage role="status">{notice}</StatusMessage>{/if}
    {#if windows && frame.wide}
      <windows.CheckoutTotal
        priceText={formatMoney(buttonAnimatedAmount, String(balance.currency || ""))}
        {t}
      />
    {/if}
    {@render payButton(block.view === "bar" || Boolean(frame.priceApart), frame)}
  {/if}
{/snippet}

{#snippet payButton(bar = false, frame?: CheckoutFrame)}
  <Button class="wide bottom-action payment-submit-button" onclick={submit} disabled={!valid}>
    {#if pendingUrl}
      {t("wa_pending_payment_continue")}
      <ExternalLink size={16} />
    {:else if frame}
      {t(frame.wide || frame.priceApart ? "wa_co_topup" : "wa_co_topup_pay")}
      {#if windows && !frame.wide}
        <strong>
          <windows.CheckoutMoney
            amount={buttonAnimatedAmount}
            currency={String(balance.currency || "")}
            animated={rolls}
          />
        </strong>
      {/if}
      {#if !bar}<LockKeyhole size={17} />{/if}
    {:else}
      {t("wa_pay", {}, "Pay")}
      <strong>
        <AnimatedNumber
          value={buttonAnimatedAmount}
          suffix={` ${currencySymbol}`}
          ariaLabel={formatMoney(buttonAnimatedAmount, balance.currency)}
          format={animatedNumberFormat}
        />
      </strong>
      <LockKeyhole size={17} />
    {/if}
  </Button>
{/snippet}

{#if windows && templated}
  <windows.CheckoutWindow
    resolved={templated}
    device={device || windows.currentCheckoutDevice()}
    open={opening.open}
    {contained}
    onclose={() => (open = contained)}
    {t}
    lang={currentLang}
    title={t("wa_balance_topup_title", {}, "Top up balance")}
    subtitle={heroAmount || stripAmount
      ? ""
      : t(
          "wa_balance_topup_description",
          {},
          "Choose an amount and a payment method. Funds will be credited after payment."
        )}
    blockTypes={["amount", "methods", "summary", "text", "divider"]}
    payment={paymentBlock}
    aboveAmount={stripAmount ? amountSum : undefined}
    currency={String(balance.currency || "")}
    barTitle={t("wa_co_topup_balance")}
    barDetail={t("wa_co_topup_now", { amount: formatMoney(balance.amount, balance.currency) })}
    class="balance-topup-dialog"
  />
{:else}
  <Dialog
    open={opening.open}
    title={t("wa_balance_topup_title", {}, "Top up balance")}
    description={t(
      "wa_balance_topup_description",
      {},
      "Choose an amount and a payment method. Funds will be credited after payment."
    )}
    closeLabel={t("wa_close")}
    onclose={() => (open = false)}
    class="balance-topup-dialog"
    {contained}
    variant={screen
      ? windows?.checkoutDialogVariant(screen, device || windows.currentCheckoutDevice())
      : undefined}
    motion={screen?.motion}
    scrollType="scroll"
  >
    <div class="balance-topup-body">
      <div class="balance-topup-current">
        <span><WalletCards size={22} /></span>
        <div>
          <small>{t("wa_balance_available", {}, "Available")}</small>
          <strong>{formatMoney(balance.amount, balance.currency)}</strong>
        </div>
      </div>
      <label class="balance-amount-field">
        <span>{t("wa_balance_topup_amount", {}, "Top-up amount")}</span>
        <div>
          <input
            type="text"
            data-part-base="field"
            value={amount}
            maxlength={24}
            inputmode="decimal"
            class={{ "amount-input-animating": inputAnimationVisible }}
            oninput={handleManualAmountInput}
            onfocus={stopInputAnimation}
          />
          <span
            class={[
              "balance-amount-animation",
              { "balance-amount-animation-visible": inputAnimationVisible },
            ]}
            aria-hidden="true"
          >
            <AnimatedNumber
              value={inputAnimatedAmount}
              format={animatedNumberFormat}
              replaceAnimations
            />
          </span>
          <b>{currencySymbol}</b>
        </div>
        <small>
          {t("wa_balance_topup_limits", { min: minimum, max: maximum }, "From {min} to {max}")}
        </small>
      </label>
      {#if presets.length}
        <div class="balance-presets">
          {#each presets as preset (preset)}
            <button
              type="button"
              class={{ active: numericAmount === preset }}
              onclick={() => selectPreset(preset)}
            >
              +{formatMoney(preset, balance.currency)}
            </button>
          {/each}
        </div>
      {/if}
      {#if availableMethods.length}
        <CheckoutPaymentFallback
          methods={paymentMethods}
          failedMethods={paymentFallback.failedMethods}
          {selectedMethod}
          disabled={busy}
          onSelect={selectMethod}
          {t}
        />
        <PaymentMethodPicker
          methods={paymentMethods}
          {selectedMethod}
          mode={paymentMethodsDisplayMode}
          {t}
          onSelect={selectMethod}
        />
      {:else}
        <EmptyCard>{t("wa_payment_methods_not_configured")}</EmptyCard>
      {/if}
      {#if error}<small class="balance-topup-error">{error}</small>{/if}
      {#if notice}<StatusMessage role="status">{notice}</StatusMessage>{/if}
      {@render payButton()}
    </div>
  </Dialog>{/if}

<style>
  /* Closer inside a group than between two; all of it fits a low screen (520 px). */
  .balance-topup-body {
    display: grid;
    gap: var(--role-space-3, 12px);
  }
  .balance-topup-current {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 10px 13px;
    border-radius: var(--radius-card);
    background: color-mix(in srgb, var(--accent) 12%, var(--panel-2));
  }
  .balance-topup-current > span {
    width: 42px;
    height: 42px;
    display: grid;
    place-items: center;
    border-radius: var(--radius-inner);
    color: var(--accent);
    background: color-mix(in srgb, var(--accent) 15%, var(--panel));
  }
  .balance-topup-current div {
    display: grid;
    gap: 3px;
  }
  /* The field between its name and its limits. */
  .balance-amount-field {
    display: grid;
    gap: 6px;
  }
  .balance-topup-current small,
  .balance-amount-field > small {
    color: var(--muted);
  }
  .balance-topup-current strong {
    font-size: 20px;
  }
  .balance-amount-field > span {
    font-weight: 700;
  }
  .balance-amount-field > div {
    position: relative;
  }
  .balance-amount-field input {
    width: 100%;
    min-height: 48px;
    padding: 0 70px 0 13px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner);
    color: var(--text);
    background: var(--role-surface-sunken, var(--panel-2));
    font: inherit;
    font-size: 18px;
    font-weight: 700;
  }
  .balance-amount-field input.amount-input-animating {
    color: transparent;
    caret-color: transparent;
  }
  .balance-amount-animation {
    position: absolute;
    top: 50%;
    left: 13px;
    z-index: 1;
    transform: translateY(-50%);
    color: var(--text);
    font-size: 18px;
    font-weight: 700;
    pointer-events: none;
    visibility: hidden;
    opacity: 0;
  }
  .balance-amount-animation-visible {
    visibility: visible;
    opacity: 1;
  }
  .balance-amount-field b {
    position: absolute;
    top: 50%;
    right: 13px;
    transform: translateY(-50%);
    color: var(--muted);
  }
  .balance-presets {
    display: flex;
    flex-wrap: wrap;
    gap: var(--role-space-2, 8px);
  }
  .balance-presets button {
    flex: 1 1 100px;
    padding: 9px 10px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner);
    color: var(--text);
    background: var(--role-surface-sunken, var(--panel-2));
    cursor: pointer;
  }
  .balance-presets button.active {
    border-color: var(--accent);
    color: var(--accent);
    background: color-mix(in srgb, var(--accent) 10%, var(--role-surface-sunken, var(--panel-2)));
  }
  .balance-topup-error {
    color: var(--danger);
  }
</style>
