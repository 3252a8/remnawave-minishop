<script module lang="ts">
  import type { GiftView } from "$lib/webapp/gifts.svelte.js";
  import type { PendingPaymentView } from "$lib/webapp/types.js";

  type GiftPendingState = {
    open: boolean;
    gifts: readonly GiftView[];
    pending: PendingPaymentView | null;
    receiptId: number;
  };

  export function isGiftPendingPayment(
    payment: PendingPaymentView | null | undefined
  ): payment is PendingPaymentView {
    return Boolean(
      payment &&
      String(payment.sale_mode || "")
        .split("|")
        .includes("gift")
    );
  }

  export function syncGiftPendingPayment(
    state: GiftPendingState,
    pendingPayment: PendingPaymentView | null | undefined,
    gifts: readonly GiftView[] = state.gifts
  ): void {
    const previousPendingId = Number(state.pending?.payment_id || 0);
    const nextPending = isGiftPendingPayment(pendingPayment) ? pendingPayment : null;
    const delivered =
      nextPending !== null &&
      gifts.some((gift) => gift.payment_id === Number(nextPending.payment_id));
    if (nextPending && !delivered) {
      state.pending = nextPending;
      return;
    }
    state.pending = null;
    if (previousPendingId && !state.open && state.receiptId === previousPendingId) {
      state.receiptId = 0;
    }
  }

  export function closeGiftDialog(
    state: Pick<GiftPendingState, "open" | "pending" | "receiptId">,
    hasReceipt: boolean
  ): void {
    if (hasReceipt || !state.pending) state.receiptId = 0;
    state.open = false;
  }
</script>

<script lang="ts">
  import "./gift-checkout.css";
  import { onMount, untrack } from "svelte";
  import { Gift, Clock } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Input from "$components/ui/input.svelte";
  import Checkbox from "$components/ui/checkbox.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { copyTextToClipboard } from "$lib/webapp/clipboard.js";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import { giftState } from "$lib/webapp/gifts.svelte.js";
  import { buildTariffCatalog, firstAvailableMethod } from "$lib/webapp/tariffs.js";
  import type { BillingStore } from "$lib/webapp/stores/billingStore.js";
  import type { PaymentMethodView, PlanView, Translate, TermUnitLabel } from "$lib/webapp/types.js";
  import type { ResolvedCheckoutBlock } from "$lib/checkout/resolve.js";
  import { activeCheckoutLayout, checkoutWindows } from "../checkout/checkoutTemplate.svelte.js";
  import PaymentCheckoutDialog from "../payment-dialogs/PaymentCheckoutDialog.svelte";
  import GiftCard from "./GiftCard.svelte";
  import GiftEntry from "./GiftEntry.svelte";
  import GiftSenderOption from "./GiftSenderOption.svelte";

  let {
    api,
    billing,
    loggedIn,
    enabled,
    methods,
    paymentMethodsDisplayMode = "dropdown",
    pendingPayment = null,
    checkoutAddonValueAnimationEnabled = true,
    checkoutAddonEditorExpandedByDefault = false,
    currentLang = "ru",
    t,
    termUnitLabel,
  }: {
    api: ApiClient["api"];
    billing: BillingStore;
    loggedIn: boolean;
    enabled?: boolean;
    methods: PaymentMethodView[];
    paymentMethodsDisplayMode?: "dropdown" | "buttons" | string;
    t: Translate;
    termUnitLabel: TermUnitLabel;
    pendingPayment?: PendingPaymentView | null;
    checkoutAddonValueAnimationEnabled?: boolean;
    checkoutAddonEditorExpandedByDefault?: boolean;
    currentLang?: string;
  } = $props();
  let plans = $state<PlanView[]>([]);
  let error = $state("");
  let busy = $state(false);
  let copied = $state(false);
  let sendEmail = $state(false);
  // What was typed stays here while the buyer looks at the other way to give it.
  let recipientEmail = $state("");
  let emailAvailable = $state(false);
  // The buyer's name as the shop would show it; empty when the account has none.
  let senderName = $state("");
  let listRequest = 0;
  const catalog = $derived(buildTariffCatalog(plans));
  const tariffMode = $derived(plans.some((plan) => Boolean(plan.tariff_key)));
  const selectedTariff = $derived(
    catalog.find((tariff) => tariff.key === billing.selectedTariffKey) || null
  );
  const selectedPlans = $derived(
    plans.filter((plan) => !tariffMode || plan.tariff_key === billing.selectedTariffKey)
  );
  const paymentMethods = $derived(
    methods.filter(
      (method) =>
        method.id !== "tribute" &&
        !String(method.id).endsWith("_subscription") &&
        !method.price_managed_externally
    )
  );
  const receipt = $derived(
    giftState.gifts.find((gift) => gift.payment_id === giftState.receiptId) || null
  );

  async function refreshGifts() {
    const request = ++listRequest;
    giftState.loading = true;
    try {
      const data = unwrap(await api("/gifts"));
      if (request !== listRequest) return;
      giftState.gifts = data.gifts;
      giftState.enabled = data.enabled;
      if (data.gifts.some((gift) => gift.payment_id === Number(giftState.pending?.payment_id)))
        giftState.pending = null;
      giftState.error = "";
    } catch {
      if (request === listRequest) giftState.error = "load_failed";
    } finally {
      if (request === listRequest) giftState.loading = false;
    }
  }

  async function purchase() {
    giftState.purchaseRequested = false;
    sendEmail = false;
    recipientEmail = "";
    giftState.showSender = false;
    busy = true;
    try {
      const options = unwrap(await api("/gifts/options"));
      giftState.enabled = options.enabled;
      if (!options.enabled) throw new Error("gift_purchase_unavailable");
      plans = options.plans as PlanView[];
      emailAvailable = options.email_available;
      senderName = options.sender_name || "";
      closeGiftDialog(giftState, Boolean(receipt));
      billing.openPaymentModal(
        tariffMode,
        catalog.length === 1,
        catalog,
        {},
        plans,
        firstAvailableMethod(paymentMethods)
      );
      billing.renewHwidDevices = false;
    } catch {
      giftState.open = true;
      error = "gift_purchase_unavailable";
    } finally {
      busy = false;
    }
  }

  async function copy(link: string) {
    copied = await copyTextToClipboard(link);
  }

  $effect(() => {
    const revision = giftState.revision;
    if (loggedIn) {
      if (typeof enabled === "boolean") giftState.enabled = enabled;
      void revision;
      void refreshGifts();
    } else {
      ++listRequest;
      giftState.enabled = false;
      giftState.loading = false;
      giftState.error = "";
      giftState.gifts = [];
      giftState.pending = null;
      giftState.receiptId = 0;
    }
  });
  $effect(() => {
    if (loggedIn && giftState.purchaseRequested && !busy) void purchase();
  });
  $effect(() => {
    giftState.recipientEmail = sendEmail ? recipientEmail : "";
    // The classic window starts over with an empty field.
    if (!sendEmail && !activeCheckoutLayout()) recipientEmail = "";
  });
  $effect(() => {
    const payment = pendingPayment;
    const gifts = giftState.gifts;
    untrack(() => syncGiftPendingPayment(giftState, payment, gifts));
  });
  onMount(() => {
    const resume = () => {
      if (loggedIn) void refreshGifts();
    };
    window.addEventListener("focus", resume);
    return () => window.removeEventListener("focus", resume);
  });
</script>

<Dialog
  class="gift-dialog"
  open={loggedIn && giftState.open}
  title={t("wa_gift_my_gifts")}
  closeLabel={t("wa_close")}
  onclose={() => closeGiftDialog(giftState, Boolean(receipt))}
>
  {#if receipt}
    <div class="gift-receive">
      <div class="gift-hero"><Gift size={44} /></div>
      <h2 class="gift-ready-title">{t("wa_gift_ready_title")}</h2>
      <p class="gift-lead">{t("wa_gift_ready_description")}</p>
      <GiftCard gift={receipt} {t} oncopy={copy} />{#if copied}<p role="status">
          {t("wa_link_copied")}
        </p>{/if}
    </div>
  {:else}
    {#if giftState.pending || giftState.receiptId}
      <div class="gift-receive gift-payment-pending">
        <div class="gift-hero"><Clock size={32} /></div>
        <h2 class="gift-ready-title">{t("wa_gift_payment_pending")}</h2>
        <p class="gift-lead">{t("wa_gift_payment_pending_description")}</p>
        {#if giftState.pending}
          <div class="gift-pending-actions">
            <Button
              disabled={billing.payBusy}
              onclick={() => giftState.pending && billing.resumePendingPayment(giftState.pending)}
              >{t("wa_gift_payment_reopen")}</Button
            >
          </div>
        {/if}
      </div>
    {/if}
    {#if error}<p class="gift-error" role="alert">{t(`wa_${error}`)}</p>{/if}
    {#if !giftState.pending}<GiftEntry {t} />{/if}
  {/if}
</Dialog>

<PaymentCheckoutDialog
  {api}
  gift
  {t}
  {termUnitLabel}
  {plans}
  {tariffMode}
  {selectedTariff}
  tariffCatalog={catalog}
  selectedTariffPlans={selectedPlans}
  methods={paymentMethods}
  {paymentMethodsDisplayMode}
  {checkoutAddonValueAnimationEnabled}
  {checkoutAddonEditorExpandedByDefault}
  {currentLang}
  singleTariffMode={catalog.length === 1}
  hasMultipleTariffs={catalog.length > 1}
  bind:paymentModalOpen={billing.paymentModalOpen}
  bind:paymentStep={billing.paymentStep}
  bind:selectedPlan={billing.selectedPlan}
  bind:selectedMethod={billing.selectedMethod}
  bind:selectedTariffKey={billing.selectedTariffKey}
  renewHwidDevices={false}
  payBusy={billing.payBusy}
  subscriptionPurchaseDescription={t("wa_gift_purchase_note")}
  closePaymentModal={billing.closePaymentModal}
  selectTariff={(tariff) => billing.selectTariff(tariff, plans)}
  continueWithSelectedTariff={() => billing.continueWithSelectedTariff(selectedPlans)}
  backToTariffList={() => billing.backToTariffList({}, catalog)}
  createPayment={(options) => {
    const emailInput = document.getElementById("gift-recipient-email");
    if (sendEmail && emailInput instanceof HTMLInputElement && !emailInput.reportValidity()) return;
    return billing.createPayment(options);
  }}
  checkoutPromoInput={billing.checkoutPromoInput}
  checkoutPromoAppliedCode={billing.checkoutPromoAppliedCode}
  checkoutPromoIsError={billing.checkoutPromoIsError}
  checkoutPromoPriceText={billing.checkoutPromoPriceText}
  checkoutPromoEffectiveAmount={billing.checkoutPromoEffectiveAmount}
  checkoutPromoStatus={billing.checkoutPromoStatus}
  checkoutPromoDiscountPercent={billing.checkoutPromoDiscountPercent}
  checkoutPromoAppliesTo={billing.checkoutPromoAppliesTo}
  checkoutPromoMinSubscriptionDays={billing.checkoutPromoMinSubscriptionDays}
  checkoutPromoExactSubscriptionDays={billing.checkoutPromoExactSubscriptionDays}
  checkoutPromoMinTrafficGb={billing.checkoutPromoMinTrafficGb}
  setCheckoutPromoInput={billing.setCheckoutPromoInput}
  applyCheckoutPromo={billing.applyCheckoutPromo}
  clearCheckoutPromo={billing.clearCheckoutPromo}
  {giftDelivery}
/>

{#snippet giftDelivery(block: ResolvedCheckoutBlock | null)}
  {const windows = $derived(checkoutWindows())}
  {#if block && windows}
    <windows.CheckoutDelivery
      view={block.view}
      {emailAvailable}
      bind:byEmail={sendEmail}
      bind:email={recipientEmail}
      bind:showSender={giftState.showSender}
      {senderName}
      note={t("wa_gift_purchase_note")}
      label={windows.localizedText(block.label, currentLang)}
      {t}
    />
  {:else if emailAvailable || senderName}
    <div class="gift-email">
      {#if emailAvailable}<label class="gift-email-toggle"
          ><Checkbox bind:checked={sendEmail} />{t("wa_gift_send_email")}</label
        >{/if}
      {#if sendEmail}<Input
          id="gift-recipient-email"
          aria-label={t("wa_gift_recipient_email")}
          type="email"
          required
          autocomplete="off"
          bind:value={recipientEmail}
          placeholder={t("wa_gift_recipient_email")}
        />
      {/if}
      {#if senderName}<GiftSenderOption
          bind:checked={giftState.showSender}
          name={senderName}
          {t}
        />{/if}
    </div>
  {/if}
{/snippet}

<style>
  .gift-email {
    border: 1px solid var(--border);
    border-radius: var(--radius-card);
    padding: 10px;
    display: grid;
    gap: 10px;
    font-size: 13px;
  }
  .gift-email-toggle {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 600;
  }
  .gift-receive {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    gap: var(--role-space-3, 12px);
  }
  .gift-ready-title {
    font-size: 20px;
    text-align: center;
    margin: 0;
  }
  .gift-payment-pending {
    gap: var(--role-space-4, 16px);
  }
  .gift-payment-pending + :global(.gift-entry),
  .gift-payment-pending + .gift-error {
    margin-top: var(--role-space-4, 16px);
  }
  .gift-pending-actions {
    display: grid;
    padding-top: 16px;
    border-top: 1px solid var(--border);
  }
  :global(.gift-dialog > .dialog-body-scroll),
  :global(.gift-dialog .scroll-area__viewport),
  :global(.gift-dialog .scroll-area__viewport > div) {
    min-width: 0;
    max-width: 100%;
  }
  :global(.gift-dialog .scroll-area__viewport > div) {
    display: block !important;
  }
  .gift-hero {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 60px;
    height: 60px;
    margin: 0 auto;
    border-radius: var(--radius-card);
    color: var(--accent);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
  }
  .gift-lead {
    text-align: center;
    color: var(--muted);
    line-height: 1.45;
    margin: 0;
  }
  .gift-error {
    color: var(--danger);
    background: color-mix(in srgb, var(--danger) 8%, transparent);
    padding: 14px;
    border-radius: var(--radius-inner);
    font-size: 13px;
    line-height: 1.6;
    margin: 0;
  }
</style>
