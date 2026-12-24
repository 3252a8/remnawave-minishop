<script lang="ts">
  import { AdminBadge, AdminField } from "$components/patterns/admin/index.js";
  import "./promoEffectRows.css";
  import { Checkbox, Input } from "$components/ui/index.js";
  import { currencyScale, majorInputToMinor, minorToMajorInput } from "$lib/admin/money";
  import type { PromoEffectKind } from "$lib/admin/promoEffectDraft";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type EffectValues = {
    bonus_days?: number | null;
    regular_traffic_gb?: number | null;
    premium_traffic_gb?: number | null;
    balance_amount_minor?: number | null;
    discount_percent?: number | null;
    duration_multiplier?: number | null;
    traffic_multiplier?: number | null;
  };

  let {
    at,
    values,
    balanceCurrency,
    exclusive = false,
    dirtyFields = {},
    bonusRequiresPayment = false,
    bonusModeDirty = false,
    onEnabledChange,
    onNumberInput,
    onBonusRequiresPaymentChange = () => {},
  }: {
    at: TranslateFn;
    values: EffectValues;
    balanceCurrency?: string;
    exclusive?: boolean;
    dirtyFields?: Partial<Record<PromoEffectKind, boolean>>;
    bonusRequiresPayment?: boolean;
    bonusModeDirty?: boolean;
    onEnabledChange: (kind: PromoEffectKind, checked: boolean) => void;
    onNumberInput: (field: PromoEffectKind, value: string) => void;
    onBonusRequiresPaymentChange?: (checked: boolean) => void;
  } = $props();

  const scale = $derived(currencyScale(balanceCurrency));
  const balanceSelected = $derived(Boolean(values.balance_amount_minor));
  let typedBalance = $state<{ text: string; minor: number } | null>(null);

  const effectOptions = $derived(
    (
      [
        {
          kind: "bonus_days",
          title: at("promo_effect_bonus_days_title", {}, "Bonus days"),
          hint: at("promo_effect_bonus_days_hint", {}, "Adds days to the user's subscription."),
          example: at(
            "promo_effect_bonus_days_example",
            {},
            "Example: 10 adds 10 days immediately or after payment, depending on grant mode."
          ),
        },
        {
          kind: "balance_amount_minor",
          title: at("promo_effect_balance_title"),
          hint: at("promo_effect_balance_hint"),
          example: at("promo_effect_balance_exclusive"),
        },
        {
          kind: "discount_percent",
          title: at("promo_effect_discount_title", {}, "Discount"),
          hint: at("promo_effect_discount_hint", {}, "Reduces the checkout amount before payment."),
          example: at("promo_effect_discount_example", {}, "Example: 15% changes 1000 to 850."),
        },
        {
          kind: "regular_traffic_gb",
          title: at("promo_effect_regular_traffic_title", {}, "Regular traffic"),
          hint: at(
            "promo_effect_regular_traffic_hint",
            {},
            "Credits persistent regular top-up traffic that remains until used."
          ),
          example: at("promo_effect_regular_traffic_example", {}, "Example: 50 adds 50 GB."),
        },
        {
          kind: "premium_traffic_gb",
          title: at("promo_effect_premium_traffic_title", {}, "Premium traffic"),
          hint: at(
            "promo_effect_premium_traffic_hint",
            {},
            "Credits persistent premium top-up traffic for premium-enabled tariffs."
          ),
          example: at("promo_effect_premium_traffic_example", {}, "Example: 20 adds 20 GB."),
        },
        {
          kind: "duration_multiplier",
          title: at("promo_effect_duration_title", {}, "Duration multiplier"),
          hint: at("promo_effect_duration_hint", {}, "Multiplies paid subscription duration."),
          example: at("promo_effect_duration_example", {}, "Example: x2 turns 1 month into 2."),
        },
        {
          kind: "traffic_multiplier",
          title: at("promo_effect_traffic_title", {}, "Traffic multiplier"),
          hint: at(
            "promo_effect_traffic_hint",
            {},
            "Multiplies the traffic amount in a traffic purchase."
          ),
          example: at("promo_effect_traffic_example", {}, "Example: x2 turns 100 GB into 200 GB."),
        },
      ] as Array<{ kind: PromoEffectKind; title: string; hint: string; example: string }>
    ).filter((option) =>
      option.kind === "balance_amount_minor" ? balanceCurrency !== undefined : !balanceSelected
    )
  );

  function inputValue(event: Event): string {
    return (event.currentTarget as HTMLInputElement).value;
  }

  function fieldLabel(kind: PromoEffectKind): string {
    if (kind === "balance_amount_minor") {
      return at("promo_label_balance_amount", { currency: balanceCurrency });
    }
    if (kind === "bonus_days") return at("promo_label_bonus_days", {}, "Bonus days");
    if (kind === "regular_traffic_gb") {
      return at("promo_label_regular_traffic_gb", {}, "Regular traffic, GB");
    }
    if (kind === "premium_traffic_gb") {
      return at("promo_label_premium_traffic_gb", {}, "Premium traffic, GB");
    }
    if (kind === "discount_percent") return at("promo_label_discount", {}, "Discount %");
    if (kind === "duration_multiplier") {
      return at("promo_label_duration_multiplier", {}, "Duration x");
    }
    return at("promo_label_traffic_multiplier", {}, "Traffic x");
  }

  function fieldValue(kind: PromoEffectKind): string {
    if (kind === "bonus_days") return String(values.bonus_days || 7);
    if (kind === "regular_traffic_gb") return String(values.regular_traffic_gb || 50);
    if (kind === "premium_traffic_gb") return String(values.premium_traffic_gb || 20);
    if (kind === "discount_percent") {
      return values.discount_percent == null ? "10" : String(values.discount_percent);
    }
    if (kind === "duration_multiplier") {
      return values.duration_multiplier == null ? "2" : String(values.duration_multiplier);
    }
    return values.traffic_multiplier == null ? "2" : String(values.traffic_multiplier);
  }

  function minValue(kind: PromoEffectKind): string {
    if (kind === "bonus_days") return "1";
    if (kind === "regular_traffic_gb" || kind === "premium_traffic_gb") return "0.001";
    if (kind === "discount_percent") return "0.01";
    return "1.001";
  }

  function stepValue(kind: PromoEffectKind): string | undefined {
    if (kind === "bonus_days") return undefined;
    if (kind === "discount_percent") return "0.01";
    return "0.001";
  }

  function maxValue(kind: PromoEffectKind): string | undefined {
    if (kind === "discount_percent") return "100";
    if (kind === "regular_traffic_gb" || kind === "premium_traffic_gb") return "1000000";
    return undefined;
  }

  function isEnabled(kind: PromoEffectKind): boolean {
    if (kind === "balance_amount_minor") return balanceSelected;
    const raw = Number(values[kind] || 0);
    if (kind === "duration_multiplier" || kind === "traffic_multiplier") return raw > 1;
    return raw > 0;
  }

  function isFixedGrantKind(kind: PromoEffectKind): boolean {
    return kind === "bonus_days" || kind === "regular_traffic_gb" || kind === "premium_traffic_gb";
  }

  function hasFixedGrant(): boolean {
    return (
      isEnabled("bonus_days") || isEnabled("regular_traffic_gb") || isEnabled("premium_traffic_gb")
    );
  }

  function hasCheckoutEffect(): boolean {
    return (
      isEnabled("discount_percent") ||
      isEnabled("duration_multiplier") ||
      isEnabled("traffic_multiplier")
    );
  }

  function fixedGrantRequiresCheckout(): boolean {
    return bonusRequiresPayment || (hasFixedGrant() && hasCheckoutEffect());
  }

  function isIncompatible(kind: PromoEffectKind): boolean {
    if (kind === "balance_amount_minor") return !balanceCurrency;
    if (isEnabled(kind)) return false;
    if (kind === "traffic_multiplier") return hasFixedGrant();
    return isFixedGrantKind(kind) && isEnabled("traffic_multiplier");
  }

  function toggleBonusRequiresPayment(checked: boolean): void {
    onBonusRequiresPaymentChange(checked);
  }

  function updateBalanceInput(text: string): void {
    const decimal = text.trim().replace(",", ".");
    const fraction = decimal.split(".")[1] || "";
    const amount = majorInputToMinor(decimal, scale);
    const minor =
      /^\d+(?:\.\d*)?$/.test(decimal) &&
      fraction.length <= scale &&
      typeof amount === "number" &&
      amount > 0 &&
      amount <= 1e15
        ? amount
        : -1;
    typedBalance = { text, minor };
    onNumberInput("balance_amount_minor", String(minor));
  }
</script>

<div class="admin-promo-effect-options">
  {#each effectOptions as option (option.kind)}
    <div
      class={[
        "admin-promo-effect-row",
        {
          "is-selected": isEnabled(option.kind),
          "is-disabled": exclusive || isIncompatible(option.kind),
          "is-dirty": dirtyFields[option.kind],
        },
      ]}
    >
      <Checkbox
        checked={isEnabled(option.kind)}
        disabled={exclusive || isIncompatible(option.kind)}
        ariaLabel={option.title}
        onCheckedChange={(checked) => {
          if (option.kind === "balance_amount_minor") typedBalance = null;
          onEnabledChange(option.kind, checked);
        }}
      />
      <div class="admin-promo-effect-copy">
        <strong>
          {option.title}
          {#if dirtyFields[option.kind]}
            <AdminBadge variant="warning">{at("settings_badge_dirty", {}, "Changed")}</AdminBadge>
          {/if}
        </strong>
        <small>{option.hint}</small>
        <span>
          {exclusive
            ? ""
            : isIncompatible(option.kind) && option.kind !== "balance_amount_minor"
              ? at(
                  "promo_effect_fixed_traffic_multiplier_incompatible",
                  {},
                  "Fixed grants cannot be combined with a traffic multiplier."
                )
              : option.example}
        </span>
      </div>
      <div class="admin-promo-effect-input">
        <AdminField label={fieldLabel(option.kind)}>
          {#if option.kind === "balance_amount_minor"}
            <Input
              class="input"
              inputmode="decimal"
              aria-label={fieldLabel(option.kind)}
              aria-required={balanceSelected}
              aria-invalid={typedBalance?.minor === -1 && values.balance_amount_minor === -1}
              disabled={exclusive || !balanceSelected}
              value={typedBalance && typedBalance.minor === values.balance_amount_minor
                ? typedBalance.text
                : values.balance_amount_minor && values.balance_amount_minor > 0
                  ? minorToMajorInput(values.balance_amount_minor, scale)
                  : ""}
              oninput={(event) => updateBalanceInput(inputValue(event))}
            />
            {#if typedBalance?.minor === -1 && values.balance_amount_minor === -1}
              <small role="alert">{at("promo_balance_amount_invalid")}</small>
            {/if}
          {:else}
            <Input
              type="number"
              class="input"
              min={minValue(option.kind)}
              max={maxValue(option.kind)}
              step={stepValue(option.kind)}
              value={fieldValue(option.kind)}
              disabled={exclusive || isIncompatible(option.kind)}
              onfocus={() => {
                if (!isEnabled(option.kind)) onEnabledChange(option.kind, true);
              }}
              oninput={(e) => {
                if (!isEnabled(option.kind)) onEnabledChange(option.kind, true);
                onNumberInput(option.kind, inputValue(e));
              }}
            />
          {/if}
        </AdminField>
      </div>
    </div>
  {/each}
  {#if !balanceSelected}
    <div class={["admin-promo-effect-mode", { "is-dirty": bonusModeDirty }]}>
      <label class="admin-promo-effect-mode-line">
        <Checkbox
          checked={fixedGrantRequiresCheckout()}
          disabled={exclusive || (hasFixedGrant() && hasCheckoutEffect())}
          ariaLabel={at("promo_bonus_mode_payment", {}, "Grant fixed bonuses after payment")}
          onCheckedChange={toggleBonusRequiresPayment}
        />
        <span class="admin-promo-effect-mode-label">
          {at("promo_bonus_mode_payment", {}, "Grant fixed bonuses after payment")}
        </span>
        <small>
          {fixedGrantRequiresCheckout()
            ? at(
                "promo_bonus_mode_payment_hint",
                {},
                "Days and fixed traffic are granted after a paid subscription purchase."
              )
            : at(
                "promo_bonus_mode_instant_hint",
                {},
                "Days and fixed traffic are granted immediately when the code is activated."
              )}
        </small>
      </label>
      {#if bonusModeDirty}
        <AdminBadge variant="warning">{at("settings_badge_dirty", {}, "Changed")}</AdminBadge>
      {/if}
    </div>
  {/if}
</div>

<style>
  .admin-promo-effect-options {
    display: grid;
    gap: 8px;
    max-width: 100%;
    min-width: 0;
  }

  .admin-promo-effect-mode {
    display: flex;
    align-items: center;
    grid-column: 1 / -1;
    gap: 8px;
    max-width: 100%;
    min-width: 0;
    padding: 6px 8px;
    border: 1px solid transparent;
    border-radius: 8px;
    background: color-mix(in srgb, var(--accent) 5%, transparent);
  }

  .admin-promo-effect-mode.is-dirty {
    border-color: color-mix(in srgb, var(--warning) 64%, var(--admin-border));
    background: color-mix(in srgb, var(--warning) 7%, transparent);
  }

  .admin-promo-effect-mode-line {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    flex: 1 1 auto;
    color: var(--admin-text);
  }

  .admin-promo-effect-mode-label {
    flex: 0 0 auto;
    color: var(--admin-text);
    font-size: 13px;
    font-weight: 650;
    line-height: 1.25;
  }

  .admin-promo-effect-mode small {
    min-width: 0;
    overflow: hidden;
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .admin-promo-effect-mode :global(.admin-badge) {
    flex: 0 0 auto;
  }

  @media (max-width: 720px) {
    .admin-promo-effect-mode {
      align-items: stretch;
      flex-direction: column;
    }

    .admin-promo-effect-mode-line {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr);
      align-items: flex-start;
      width: 100%;
    }

    .admin-promo-effect-mode-label {
      min-width: 0;
    }

    .admin-promo-effect-mode small {
      grid-column: 2;
      white-space: normal;
    }

    .admin-promo-effect-mode :global(.admin-badge) {
      align-self: flex-start;
    }
  }
</style>
