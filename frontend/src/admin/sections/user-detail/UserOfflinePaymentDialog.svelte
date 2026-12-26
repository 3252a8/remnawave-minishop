<script lang="ts">
  import { onMount } from "svelte";
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { Checkbox, DateInput, Input } from "$components/ui/index.js";
  import { getAdminApi, getUsersStore } from "$lib/admin/context";
  import type { OfflinePaymentMethod } from "$lib/admin/stores/usersStoreOfflinePayment";
  import { unwrap } from "$lib/webapp/publicApi";
  import { billingDurationDays } from "$lib/webapp/subscriptionPeriods.js";
  import type { BillingPlan } from "$lib/webapp/tariffs.js";
  import { subscriptionProviderWithCode } from "./subscriptionSourceLabels";
  import type { TranslateFn } from "./userDetailTypes";

  type Subscription = {
    tariff_key?: string | null;
    start_date?: string | null;
    end_date?: string | null;
    provider?: string | null;
    promo_code?: string | null;
  };

  let {
    at,
    mode,
    subscription = null,
    tariffLabel = "",
    onclose,
  }: {
    at: TranslateFn;
    /** "extend" records a payment that buys days; "mark" pays for the granted subscription. */
    mode: "extend" | "mark";
    subscription?: Subscription | null;
    tariffLabel?: string;
    onclose: () => void;
  } = $props();

  const api = getAdminApi();
  const usersStore = getUsersStore();
  const requestId = crypto.randomUUID();
  const today = new Date().toISOString().slice(0, 10);
  const locale = $derived(at("calendar_locale", {}, "en"));
  const methods: { value: OfflinePaymentMethod; key: string; fallback: string }[] = [
    { value: "card", key: "user_offline_payment_method_card", fallback: "Card transfer" },
    { value: "cash", key: "user_offline_payment_method_cash", fallback: "Cash" },
    { value: "other", key: "user_offline_payment_method_other", fallback: "Other" },
  ];

  let plans = $state<BillingPlan[]>([]);
  let loading = $state(true);
  let currency = $state("");
  let tariffKey = $state("");
  let planId = $state("");
  let amount = $state("");
  let method = $state<OfflinePaymentMethod>("card");
  let paidOn = $state("");
  let note = $state("");
  let notifyUser = $state(true);

  const currentTariff = $derived(String(subscription?.tariff_key || ""));
  const tariffItems = $derived([
    ...new Map(
      plans.map((plan) => [
        String(plan.tariff_key || ""),
        {
          value: String(plan.tariff_key || ""),
          label: String(plan.tariff_name || at("gifts_subscription")),
        },
      ])
    ).values(),
  ]);
  const periodItems = $derived(
    plans
      .filter((plan) => String(plan.tariff_key || "") === tariffKey)
      .map((plan) => ({
        value: String(plan.id),
        label: at("gifts_days", { days: billingDurationDays(plan) }),
      }))
  );
  const plan = $derived(
    plans.find((item) => String(item.tariff_key || "") === tariffKey && String(item.id) === planId)
  );
  const days = $derived(plan ? (billingDurationDays(plan) ?? 0) : 0);
  const amountValue = $derived(Number(String(amount).replace(",", ".")));
  const valid = $derived(
    !loading &&
      Boolean(currency) &&
      amountValue >= 0.01 &&
      amountValue <= 10_000_000 &&
      Number(amountValue.toFixed(2)) === amountValue &&
      Boolean(paidOn) &&
      paidOn <= today &&
      (mode === "mark" || days > 0)
  );
  const newEnd = $derived.by(() => {
    if (mode !== "extend" || !days) return "";
    const end = subscription?.end_date ? Date.parse(subscription.end_date) : NaN;
    const base = Math.max(Number.isFinite(end) ? end : 0, Date.now());
    return formatDay(new Date(base + days * 86_400_000).toISOString());
  });

  function formatDay(iso: string | null | undefined): string {
    if (!iso) return "—";
    const date = new Date(iso);
    return Number.isNaN(date.getTime())
      ? "—"
      : date.toLocaleDateString(locale, { timeZone: "UTC" });
  }

  function choosePlan(id: string) {
    planId = id;
    if (mode === "extend") amount = String(Number(plan?.price) || "");
  }

  function chooseTariff(value: string) {
    tariffKey = value;
    choosePlan(String(plans.find((item) => String(item.tariff_key || "") === value)?.id || ""));
  }

  onMount(() => {
    paidOn =
      mode === "mark" && subscription?.start_date ? subscription.start_date.slice(0, 10) : today;
    void (async () => {
      try {
        const result = unwrap(await api("/admin/gifts/options"));
        plans = "plans" in result ? (result.plans as BillingPlan[]) : [];
        currency = String(
          ("currency" in result && result.currency) || plans[0]?.currency || ""
        ).toUpperCase();
      } catch {
        plans = [];
      } finally {
        loading = false;
      }
      chooseTariff(currentTariff || String(plans[0]?.tariff_key || ""));
    })();
  });

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (!valid || usersStore.userActionBusy) return;
    const done = await usersStore.recordOfflinePayment({
      requestId,
      amount: amountValue,
      currency,
      method,
      paidOn,
      note: note.trim(),
      ...(mode === "extend"
        ? { periodDays: days, tariffKey: tariffKey || undefined, notifyUser }
        : {}),
    });
    if (done) onclose();
  }
</script>

<Dialog
  open
  mobileFullscreen
  class="admin-dialog admin-offline-payment-dialog"
  title={mode === "extend"
    ? at("user_offline_payment_accept_title", {}, "Accept a payment made outside the shop")
    : at("user_offline_payment_mark_title", {}, "Mark the subscription as paid")}
  description={mode === "extend"
    ? at(
        "user_offline_payment_accept_hint",
        {},
        "A transfer, cash or another payment made outside the payment systems."
      )
    : at(
        "user_offline_payment_mark_hint",
        {},
        "For a subscription granted from the admin panel after a payment made outside the shop."
      )}
  closeLabel={at("close", {}, "Close")}
  onclose={() => {
    if (!usersStore.userActionBusy) onclose();
  }}
>
  <form class="offline-payment-form" onsubmit={submit}>
    {#if mode === "mark" && subscription}
      <dl class="offline-payment-facts">
        <div>
          <dt>{at("user_label_tariff", {}, "Tariff")}</dt>
          <dd>{tariffLabel || "—"}</dd>
        </div>
        <div>
          <dt>{at("user_offline_payment_term", {}, "Term")}</dt>
          <dd>{formatDay(subscription.start_date)} – {formatDay(subscription.end_date)}</dd>
        </div>
        <div>
          <dt>{at("user_label_provider", {}, "Provider")}</dt>
          <dd>{subscriptionProviderWithCode(subscription, at)}</dd>
        </div>
      </dl>
    {/if}
    <div class="offline-payment-row">
      <AdminField label={at("user_offline_payment_amount", { currency }, "Amount, {currency}")}>
        <Input
          class="input"
          type="number"
          min="0.01"
          max="10000000"
          step="0.01"
          bind:value={amount}
          aria-label={at("user_offline_payment_amount", { currency }, "Amount, {currency}")}
        />
      </AdminField>
      <AdminField label={at("user_offline_payment_paid_on", {}, "Payment date")}>
        <DateInput
          bind:value={paidOn}
          ariaLabel={at("user_offline_payment_paid_on", {}, "Payment date")}
          {locale}
          clearLabel={at("clear_date", {}, "Clear date")}
        />
      </AdminField>
    </div>
    <div class="offline-payment-method">
      <span id="offline-payment-method-label" class="offline-payment-method-label"
        >{at("user_offline_payment_method", {}, "Payment method")}</span
      >
      <div
        class="admin-user-extend-mode"
        role="group"
        aria-labelledby="offline-payment-method-label"
      >
        {#each methods as item (item.value)}
          <AdminButton
            size="sm"
            aria-pressed={method === item.value}
            onclick={() => (method = item.value)}>{at(item.key, {}, item.fallback)}</AdminButton
          >
        {/each}
      </div>
    </div>
    {#if loading}
      <p class="admin-muted">{at("loading", {}, "Loading…")}</p>
    {:else if !currency}
      <p role="alert"
        >{at(
          "error_payment_currency_changed",
          {},
          "Reopen the form to check the shop currency."
        )}</p
      >
    {:else if mode === "extend"}
      {#if periodItems.length}
        <div class="offline-payment-row">
          {#if !currentTariff && tariffItems.length > 1}
            <AdminField label={at("user_tariff_select_label", {}, "Tariff")}>
              <AdminSelect
                value={tariffKey}
                items={tariffItems}
                ariaLabel={at("user_tariff_select_label", {}, "Tariff")}
                onValueChange={chooseTariff}
              />
            </AdminField>
          {/if}
          <AdminField label={at("user_offline_payment_period", {}, "Paid period")}>
            <AdminSelect
              value={planId}
              items={periodItems}
              ariaLabel={at("user_offline_payment_period", {}, "Paid period")}
              onValueChange={choosePlan}
            />
          </AdminField>
        </div>
      {:else}
        <p role="alert">{at("gifts_no_plans", {}, "No subscription plans are available.")}</p>
      {/if}
    {/if}
    <AdminField label={at("user_offline_payment_note", {}, "Comment")}>
      <Input
        class="input"
        maxlength={500}
        bind:value={note}
        placeholder={at("user_offline_payment_note_placeholder", {}, "Optional note for the audit")}
        aria-label={at("user_offline_payment_note", {}, "Comment")}
      />
    </AdminField>
    {#if mode === "extend"}
      <label class="offline-payment-check">
        <Checkbox
          bind:checked={notifyUser}
          ariaLabel={at("user_offline_payment_notify", {}, "Notify the user")}
        />
        <span>{at("user_offline_payment_notify", {}, "Notify the user")}</span>
      </label>
    {/if}
    <div class="offline-payment-summary">
      {#if mode === "extend"}
        <strong
          >{at(
            "user_offline_payment_extends_until",
            { date: newEnd || "—" },
            "The subscription will run until {date}"
          )}</strong
        >
      {:else}
        <strong>{at("user_offline_payment_term_kept", {}, "The term does not change")}</strong>
      {/if}
      <span
        >{at(
          "user_offline_payment_revenue",
          { amount: amount || "0", currency, date: formatDay(paidOn) },
          "{amount} {currency} count as revenue on {date}, without a provider fee."
        )}</span
      >
      <span
        >{at(
          "user_offline_payment_no_bonus",
          {},
          "Referral program bonuses are not granted for a payment recorded by hand."
        )}</span
      >
    </div>
    <div class="offline-payment-actions">
      <AdminButton variant="ghost" disabled={usersStore.userActionBusy} onclick={onclose}
        >{at("cancel", {}, "Cancel")}</AdminButton
      >
      <AdminButton type="submit" variant="primary" disabled={!valid || usersStore.userActionBusy}
        >{mode === "extend"
          ? at("user_offline_payment_accept", {}, "Accept payment")
          : at("user_offline_payment_mark", {}, "Mark as paid")}</AdminButton
      >
    </div>
  </form>
</Dialog>

<style>
  .offline-payment-form {
    display: grid;
    gap: 14px;
  }

  .offline-payment-row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .offline-payment-method {
    display: grid;
    gap: 6px;
  }

  .offline-payment-method-label {
    font-size: 13px;
    font-weight: 600;
  }

  .offline-payment-facts {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin: 0;
    padding: 12px 14px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }

  .offline-payment-facts dt {
    color: var(--admin-muted);
    font-size: 12px;
  }

  .offline-payment-facts dd {
    margin: 3px 0 0;
    font-size: 13px;
    font-weight: 600;
  }

  .offline-payment-check {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
  }

  .offline-payment-summary {
    display: grid;
    gap: 4px;
    padding: 12px 14px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    font-size: 12px;
    color: var(--admin-muted);
  }

  .offline-payment-summary strong {
    color: var(--admin-text);
    font-size: 14px;
  }

  .offline-payment-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  :global(.admin-offline-payment-dialog) {
    width: min(100%, 560px);
  }

  @media (max-width: 520px) {
    .offline-payment-row,
    .offline-payment-facts {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
