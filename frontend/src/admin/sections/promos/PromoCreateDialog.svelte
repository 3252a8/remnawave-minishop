<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import PromoSubscriptionRestrictions from "./PromoSubscriptionRestrictions.svelte";
  import PromoPartnerAssignment from "./PromoPartnerAssignment.svelte";
  import PromoTariffTarget from "./PromoTariffTarget.svelte";
  import PromoNewCustomersField from "./PromoNewCustomersField.svelte";
  import PromoUserLimitField from "./PromoUserLimitField.svelte";
  import { allowsRepeatPurchases } from "$lib/admin/promoEffectDraft";
  import PromoEffectSelector from "./PromoEffectSelector.svelte";
  import type { CreateNumberField, PromoDraft, PromoEffectKind } from "$lib/admin/promoEffectDraft";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type ScopeItem = { value: string; label: string };

  type Props = {
    searchPartners: (q: string) => Promise<{ value: string; label: string }[]>;
    at: TranslateFn;
    draft: PromoDraft;
    balanceCurrency: string;
    /** A create request is in flight. */
    creating?: boolean;
    onBonusRequiresPaymentChange: (checked: boolean) => void;
    onClose: () => void;
    onCodeInput: (code: string) => void;
    onCreate: () => void | Promise<void>;
    onEffectEnabledChange: (kind: PromoEffectKind, checked: boolean) => void;
    onNumberInput: (field: CreateNumberField, value: string) => void;
    onScopeChange: (scope: string) => void;
    onUserLimitChange: (value: number | null) => void;
    open: boolean;
    scopeItems: ScopeItem[];
    tariffItems: ScopeItem[];
    upgradeTargets: ScopeItem[];
    onRestrictionsChange: (patch: Partial<PromoDraft>) => void;
    usesCheckout: boolean;
  };

  let {
    at,
    draft,
    balanceCurrency,
    creating = false,
    onBonusRequiresPaymentChange,
    onClose,
    onCodeInput,
    onCreate,
    onEffectEnabledChange,
    onNumberInput,
    onScopeChange,
    onUserLimitChange,
    open,
    scopeItems,
    tariffItems,
    upgradeTargets,
    searchPartners,
    onRestrictionsChange,
    usesCheckout,
  }: Props = $props();

  function inputValue(event: Event): string {
    return (event.currentTarget as HTMLInputElement).value;
  }

  function hasFixedGrant(promo: PromoDraft): boolean {
    return (
      Number(promo.bonus_days || 0) > 0 ||
      Number(promo.regular_traffic_gb || 0) > 0 ||
      Number(promo.premium_traffic_gb || 0) > 0
    );
  }
</script>

<Dialog
  {open}
  title={at("promo_create_title", {}, "Create code")}
  closeLabel={at("close", {}, "Close")}
  onclose={onClose}
  class="admin-dialog admin-promo-dialog admin-promo-create-dialog"
>
  <div class="admin-promo-edit-body admin-promo-create-body" data-dialog-content>
    <div class="admin-promo-edit-summary">
      <div class="admin-promo-edit-summary-main">
        <span>{at("promo_label_code", {}, "Code")}</span>
        <strong>{draft.code || "AUTO"}</strong>
      </div>
      <div class="admin-promo-edit-summary-meta">
        <span class="admin-promo-edit-summary-uses">
          {draft.max_activations || 1}/{draft.max_activations || 1}
        </span>
      </div>
    </div>

    <div
      class={[
        "admin-promo-settings-grid",
        { "admin-promo-balance-selected": Boolean(draft.balance_amount_minor) },
      ]}
    >
      <section class="admin-editor-section admin-promo-editor-section admin-promo-basics-section">
        <header class="admin-editor-section-head">
          <div class="admin-editor-section-title">
            <strong>{at("promo_section_basics", {}, "Basics")}</strong>
          </div>
        </header>
        <div class="admin-promo-fields-grid admin-promo-basics-grid">
          <div class="admin-promo-field-shell">
            <AdminField label={at("promo_label_code", {}, "Code")}>
              <Input
                type="text"
                class="input"
                value={draft.code || ""}
                oninput={(event) => onCodeInput(inputValue(event))}
                placeholder="AUTO"
              />
            </AdminField>
          </div>
          <div class="admin-promo-field-shell">
            <AdminField label={at("promo_label_scope", {}, "Scope")}>
              <AdminSelect
                value={draft.applies_to || "all"}
                disabled={Boolean(draft.balance_amount_minor)}
                items={scopeItems}
                placeholder={at("promo_label_scope", {}, "Scope")}
                onValueChange={onScopeChange}
              />
            </AdminField>
          </div>
          <div class="admin-promo-field-shell">
            <AdminField label={at("promo_label_max_activations", {}, "Max uses")}>
              <Input
                type="number"
                class="input"
                min="1"
                value={String(draft.max_activations)}
                oninput={(event) => onNumberInput("max_activations", inputValue(event))}
              />
            </AdminField>
          </div>
          <div class="admin-promo-field-shell">
            <AdminField label={at("promo_label_valid_days", {}, "Valid days")}>
              <Input
                type="number"
                class="input"
                min="0"
                value={draft.valid_days ? String(draft.valid_days) : ""}
                oninput={(event) => onNumberInput("valid_days", inputValue(event))}
              />
            </AdminField>
          </div>
          <PromoNewCustomersField
            {at}
            checked={Boolean(draft.new_customers_only)}
            disabled={Boolean(draft.target_tariff_key)}
            onChange={(new_customers_only) => onRestrictionsChange({ new_customers_only })}
          />
          {#if allowsRepeatPurchases(draft)}
            <PromoUserLimitField
              {at}
              value={draft.max_uses_per_user}
              onChange={onUserLimitChange}
            />
          {/if}
        </div>
      </section>

      {#if !draft.balance_amount_minor}
        <section
          class="admin-editor-section admin-promo-editor-section admin-promo-eligibility-section"
        >
          <header class="admin-editor-section-head">
            <div class="admin-editor-section-title">
              <strong>{at("promo_col_eligibility", {}, "Eligibility")}</strong>
              <small>
                {usesCheckout
                  ? at(
                      "promo_conditions_hint",
                      {},
                      "Optional purchase requirements checked before the code can be applied."
                    )
                  : at(
                      "promo_conditions_disabled_for_instant_bonus",
                      {},
                      "Instant bonus-day grants do not use purchase requirements."
                    )}
              </small>
            </div>
          </header>
          <div class="admin-promo-fields-grid admin-promo-eligibility-grid">
            <PromoSubscriptionRestrictions
              {at}
              {tariffItems}
              tariffKey={draft.subscription_tariff_key}
              durationDays={draft.exact_subscription_days}
              disabled={!usesCheckout ||
                !["all", "subscription"].includes(draft.applies_to ?? "all")}
              onTariffChange={(subscription_tariff_key) =>
                onRestrictionsChange({ subscription_tariff_key })}
              onDurationChange={(exact_subscription_days) =>
                onRestrictionsChange({ exact_subscription_days })}
            />
            <div class="admin-promo-field-shell">
              <AdminField label={at("promo_label_min_days", {}, "Minimum duration, days")}>
                <Input
                  type="number"
                  class="input"
                  min="1"
                  disabled={!usesCheckout}
                  value={draft.min_subscription_days == null
                    ? ""
                    : String(draft.min_subscription_days)}
                  oninput={(event) => onNumberInput("min_subscription_days", inputValue(event))}
                />
              </AdminField>
            </div>
            <div class="admin-promo-field-shell">
              <AdminField label={at("promo_label_min_gb", {}, "Min GB")}>
                <Input
                  type="number"
                  class="input"
                  min="0"
                  step="0.01"
                  disabled={!usesCheckout || hasFixedGrant(draft)}
                  value={draft.min_traffic_gb == null ? "" : String(draft.min_traffic_gb)}
                  oninput={(event) => onNumberInput("min_traffic_gb", inputValue(event))}
                />
              </AdminField>
            </div>
          </div>
        </section>
      {/if}

      <section class="admin-editor-section admin-promo-editor-section admin-promo-effect-section">
        <header class="admin-editor-section-head">
          <div class="admin-editor-section-title">
            <strong>{at("promo_col_effect", {}, "Effect")}</strong>
            {#if !draft.balance_amount_minor}
              <small>
                {at("promo_effect_multiple_hint", {}, "Select one or more effects to combine.")}
              </small>
            {/if}
          </div>
        </header>
        {#if !draft.balance_amount_minor}
          <PromoPartnerAssignment
            {at}
            disabled={Boolean(draft.target_tariff_key)}
            discount={draft.discount_percent}
            partnerId={draft.partner_id}
            enabled={draft.partner_enabled}
            search={searchPartners}
            onchange={onRestrictionsChange}
          />
          <PromoTariffTarget
            {at}
            items={upgradeTargets}
            value={draft.target_tariff_key}
            onchange={(patch) => onRestrictionsChange(patch as Partial<PromoDraft>)}
          />
        {/if}
        <PromoEffectSelector
          exclusive={Boolean(draft.target_tariff_key)}
          {at}
          {balanceCurrency}
          values={draft}
          bonusRequiresPayment={Boolean(draft.bonus_requires_payment)}
          onEnabledChange={onEffectEnabledChange}
          {onNumberInput}
          {onBonusRequiresPaymentChange}
        />
      </section>
    </div>

    <div class="admin-dialog-actions admin-promo-dialog-actions">
      <AdminButton onclick={onClose}>{at("btn_cancel", {}, "Cancel")}</AdminButton>
      <AdminButton
        variant="primary"
        disabled={creating || draft.balance_amount_minor === -1 || draft.max_uses_per_user === 0}
        onclick={onCreate}
      >
        {at("btn_create", {}, "Create")}
      </AdminButton>
    </div>
  </div>
</Dialog>
