<script lang="ts">
  import type { Snippet } from "svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminCopyableValue,
    AdminSectionHeader,
    AdminTrafficCard,
  } from "$components/patterns/admin/index.js";
  import { Separator, Tabs } from "$components/ui/primitives.js";
  import type { AdminUserDetail } from "$lib/admin/stores/usersStoreState";
  import { isUnpaidSubscription } from "$lib/webapp/subscriptionSources";
  import type { DateFormatter, TranslateFn } from "./userDetailTypes";
  import {
    subscriptionActivationPromoCode,
    subscriptionProviderLabel,
    tariffBindingSourceLabel,
  } from "./subscriptionSourceLabels";
  import UserOfflinePaymentDialog from "./UserOfflinePaymentDialog.svelte";

  let {
    at,
    openedUserDetail,
    fmtDate,
    subscriptionDisplayLabel,
    pretty,
    hwidLimitLabel,
    trafficOfLabel,
    trafficLeftLabel,
    trafficPercentValue,
    trialSummaryText,
    onCopyValue,
    quickActions,
  }: {
    at: TranslateFn;
    openedUserDetail: AdminUserDetail;
    fmtDate: DateFormatter;
    subscriptionDisplayLabel: (sub: Record<string, unknown> | null | undefined) => string;
    pretty: (value: unknown) => string;
    hwidLimitLabel: (sub: Record<string, unknown> | null | undefined) => string;
    trafficOfLabel: (used: unknown, limit: unknown) => string;
    trafficLeftLabel: (used: unknown, limit: unknown) => string;
    trafficPercentValue: (left: unknown, total: unknown) => number;
    trialSummaryText: (trial: Record<string, unknown> | null | undefined) => string;
    onCopyValue?: (value: string) => void;
    quickActions?: Snippet;
  } = $props();

  let offlinePayment = $state<"extend" | "mark" | null>(null);
  const unpaid = $derived(isUnpaidSubscription(openedUserDetail.active_subscription));
  const activationPromoCode = $derived(
    subscriptionActivationPromoCode(openedUserDetail.active_subscription)
  );
</script>

<Tabs.Content value="subscription" class="admin-tabs-content">
  {#if openedUserDetail.active_subscription}
    <ul class="admin-meta-list admin-user-subscription-facts">
      <li>
        <span>{at("user_label_active_until", {}, "Active until")}</span><strong
          >{fmtDate(openedUserDetail.active_subscription.end_date)}</strong
        >
      </li>
      <li>
        <span>{at("user_label_tariff", {}, "Tariff")}</span><strong
          >{subscriptionDisplayLabel(openedUserDetail.active_subscription)}</strong
        >
      </li>
      {#if openedUserDetail.active_subscription.tariff_binding_source}
        <li>
          <span>{at("user_label_tariff_binding_source", {}, "Tariff binding")}</span>
          <strong
            >{tariffBindingSourceLabel(
              openedUserDetail.active_subscription.tariff_binding_source,
              at
            )}</strong
          >
        </li>
      {/if}
      <li>
        <span>{at("user_label_auto_renew", {}, "Auto-renew")}</span><strong
          >{pretty(openedUserDetail.active_subscription.auto_renew_enabled)}</strong
        >
      </li>
      <li>
        <span>{at("user_label_provider", {}, "Provider")}</span><strong
          class="admin-user-subscription-provider"
          >{subscriptionProviderLabel(
            openedUserDetail.active_subscription.provider,
            at
          )}{#if activationPromoCode}<AdminCopyableValue
              wrap
              class="admin-user-subscription-promo-code"
              value={activationPromoCode}
              copyLabel={at("copy_value", { value: activationPromoCode }, "Copy {value}")}
              kind="promo-code"
              oncopy={(value) => onCopyValue?.(value)}
            />{/if}{#if unpaid}<AdminBadge variant="warning"
              >{at("user_subscription_unpaid", {}, "Not paid")}</AdminBadge
            >{/if}</strong
        >
      </li>
      <li>
        <span>{at("user_label_hwid_devices", {}, "HWID devices")}</span><strong
          >{hwidLimitLabel(openedUserDetail.active_subscription)}</strong
        >
      </li>
    </ul>
    {#if unpaid}
      <div class="admin-user-unpaid-note" role="status">
        <p>
          {at(
            "user_subscription_unpaid_hint",
            {},
            "Nobody paid for this subscription, so the dashboard counts it as free."
          )}
        </p>
        <AdminButton size="sm" onclick={() => (offlinePayment = "mark")}
          >{at("user_offline_payment_mark", {}, "Mark as paid")}</AdminButton
        >
      </div>
    {/if}
    <div class="admin-traffic-summary">
      <AdminTrafficCard
        title={at("user_label_main_traffic", {}, "Main Traffic")}
        value={trafficOfLabel(
          openedUserDetail.active_subscription.traffic_used_bytes,
          openedUserDetail.active_subscription.traffic_limit_bytes
        )}
        left={at(
          "user_traffic_left",
          {
            left: trafficLeftLabel(
              openedUserDetail.active_subscription.traffic_used_bytes,
              openedUserDetail.active_subscription.traffic_limit_bytes
            ),
          },
          "Left: {left}"
        )}
        percent={trafficPercentValue(
          openedUserDetail.active_subscription.traffic_used_bytes,
          openedUserDetail.active_subscription.traffic_limit_bytes
        )}
        warning={openedUserDetail.active_subscription.is_throttled}
        label={at("aria_label_main_traffic", {}, "Main traffic usage")}
      />
      {#if openedUserDetail.active_subscription.premium_unlimited_override}
        <AdminTrafficCard
          premium
          title={at("user_label_premium_squads", {}, "Premium Squads")}
          value={at(
            "user_premium_unlimited_value",
            {
              used: trafficLeftLabel(0, openedUserDetail.active_subscription.premium_used_bytes),
            },
            "∞ (used {used})"
          )}
          left={at("user_premium_unlimited_hint", {}, "Unlimited (admin override)")}
          percent={0}
          warning={false}
          label={at("aria_label_premium_traffic", {}, "Premium traffic usage")}
        />
      {:else if Number(openedUserDetail.active_subscription.premium_limit_bytes || 0) > 0}
        <AdminTrafficCard
          premium
          title={at("user_label_premium_squads", {}, "Premium Squads")}
          value={trafficOfLabel(
            openedUserDetail.active_subscription.premium_used_bytes,
            openedUserDetail.active_subscription.premium_limit_bytes
          )}
          left={at(
            "user_traffic_left",
            {
              left: trafficLeftLabel(
                openedUserDetail.active_subscription.premium_used_bytes,
                openedUserDetail.active_subscription.premium_limit_bytes
              ),
            },
            "Left: {left}"
          )}
          percent={trafficPercentValue(
            openedUserDetail.active_subscription.premium_used_bytes,
            openedUserDetail.active_subscription.premium_limit_bytes
          )}
          warning={openedUserDetail.active_subscription.premium_is_limited}
          label={at("aria_label_premium_traffic", {}, "Premium traffic usage")}
        />
      {/if}
    </div>
  {:else}
    <p class="admin-muted">{at("user_no_active_subscription", {}, "No active subscription")}</p>
  {/if}

  {@render quickActions?.()}

  <section class="admin-user-action-sheet admin-user-offline-payment">
    <AdminSectionHeader
      title={at("user_offline_payment_title", {}, "Payment outside the shop")}
      description={at(
        "user_offline_payment_description",
        {},
        "A transfer, cash or another payment made outside the payment systems. It extends the subscription like a purchase and counts as revenue."
      )}
    />
    <div class="admin-user-action-sheet-body admin-user-offline-payment-body">
      <AdminButton variant="primary" onclick={() => (offlinePayment = "extend")}
        >{at("user_offline_payment_accept", {}, "Accept payment")}</AdminButton
      >
    </div>
  </section>
  {#if offlinePayment}
    <UserOfflinePaymentDialog
      {at}
      mode={offlinePayment}
      subscription={openedUserDetail.active_subscription}
      tariffLabel={subscriptionDisplayLabel(openedUserDetail.active_subscription)}
      onclose={() => (offlinePayment = null)}
    />
  {/if}

  {#if openedUserDetail?.trial}
    <ul class="admin-meta-list admin-user-trial-facts">
      <li>
        <span>{at("user_label_trial", {}, "Trial")}</span><strong
          >{trialSummaryText(openedUserDetail.trial)}</strong
        >
      </li>
      {#if openedUserDetail.trial.used && openedUserDetail.trial.latest_end_date}
        <li>
          <span>{at("user_label_trial_until", {}, "Trial until")}</span><strong
            >{fmtDate(openedUserDetail.trial.latest_end_date)}</strong
          >
        </li>
      {/if}
      {#if Number(openedUserDetail.trial.count || 0) > 1}
        <li>
          <span>{at("user_label_trial_count", {}, "Trials")}</span><strong
            >{openedUserDetail.trial.count}</strong
          >
        </li>
      {/if}
      {#if openedUserDetail.trial.last_reset_at}
        <li>
          <span>{at("user_label_trial_reset_at", {}, "Trial reset")}</span><strong
            >{fmtDate(openedUserDetail.trial.last_reset_at)}</strong
          >
        </li>
      {/if}
    </ul>
  {/if}

  {#if (openedUserDetail.subscriptions || []).length}
    <Separator.Root class="admin-separator" />
    <div class="admin-subsection-title">
      {at(
        "user_history_title",
        { count: openedUserDetail.subscriptions.length },
        "Subscription History · {count}"
      )}
    </div>
    <div class="admin-mini-list">
      {#each openedUserDetail.subscriptions.slice(0, 8) as sub (sub.subscription_id)}
        <div class="admin-mini-list-row">
          <div>
            <strong>{subscriptionDisplayLabel(sub)}</strong>
            <small
              >{at("user_history_until", { date: fmtDate(sub.end_date) }, "until {date}")}</small
            >
          </div>
          {#if sub.suspended_at}
            <AdminBadge variant="warning"
              >{at(
                sub.is_active
                  ? "user_subscription_suspension_pending"
                  : "user_subscription_suspended"
              )}</AdminBadge
            >
          {:else if sub.is_active}
            <AdminBadge variant="success">{at("user_history_active", {}, "Active")}</AdminBadge>
          {:else}
            <AdminBadge variant="muted"
              >{sub.status_from_panel || at("user_history_status_panel", {}, "History")}</AdminBadge
            >
          {/if}
        </div>
      {/each}
    </div>
  {/if}
</Tabs.Content>

<style>
  .admin-user-subscription-provider {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .admin-user-subscription-provider :global(.admin-user-subscription-promo-code) {
    margin: 0;
    padding: 1px 6px;
    border: 1px solid var(--admin-border);
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    line-height: 1.4;
  }

  .admin-user-unpaid-note {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 16px;
    padding: 12px 14px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }

  .admin-user-unpaid-note p {
    margin: 0;
    font-size: 13px;
  }

  .admin-user-offline-payment {
    margin-top: 12px;
  }

  .admin-user-offline-payment-body {
    display: flex;
    justify-content: flex-start;
  }
</style>
