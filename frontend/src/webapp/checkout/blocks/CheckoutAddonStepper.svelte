<script lang="ts">
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import { Minus, Plus } from "$components/ui/icons.js";
  import { formatMoney, formatTrafficGb } from "$lib/webapp/formatters.js";
  import { isStarsPaymentMethod, type CheckoutAddonOption } from "$lib/webapp/tariffs.js";
  import type {
    CheckoutAddonDefinition,
    CheckoutAddonKind,
    CheckoutAddonSelection,
    Translate,
  } from "$lib/webapp/types.js";

  let {
    addons = {},
    selection,
    currency = "RUB",
    method = "",
    disabled = false,
    showPremium = true,
    premiumTitle = "",
    t,
    onChange,
  }: {
    addons?: Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>>;
    selection: CheckoutAddonSelection;
    currency?: string;
    /** The payment method: with Telegram Stars the prices are in Stars. */
    method?: string;
    /** The method cannot sell add-ons: the amounts stay as they are, with the reason. */
    disabled?: boolean;
    showPremium?: boolean;
    /** The store's own name of premium traffic. */
    premiumTitle?: string;
    t: Translate;
    onChange: (kind: CheckoutAddonKind, value: number) => void;
  } = $props();

  const KINDS: CheckoutAddonKind[] = ["devices", "traffic", "premium_traffic"];
  const rows = $derived(
    KINDS.filter(
      (kind) => (kind !== "premium_traffic" || showPremium) && addons[kind]?.options?.length
    )
  );

  // Inside a templated window another amount ticks.
  const haptics = checkoutHaptics();

  function optionValue(
    kind: CheckoutAddonKind,
    option: { extra_units: number; total_units: number }
  ) {
    return kind === "devices" ? Number(option.extra_units || 0) : Number(option.total_units || 0);
  }

  function selectedValue(kind: CheckoutAddonKind): number {
    if (kind === "devices") return Number(selection.device_count || 0);
    const value = kind === "traffic" ? selection.regular_limit_gb : selection.premium_limit_gb;
    return Number(value ?? addons[kind]?.base_units ?? 0);
  }

  function index(kind: CheckoutAddonKind): number {
    const options = addons[kind]?.options || [];
    const value = selectedValue(kind);
    const found = options.findIndex((option) => Math.abs(optionValue(kind, option) - value) < 1e-9);
    return found < 0 ? 0 : found;
  }

  function step(kind: CheckoutAddonKind, delta: number) {
    const options = addons[kind]?.options || [];
    const next = options[index(kind) + delta];
    if (!next) return;
    haptics.selection();
    onChange(kind, optionValue(kind, next));
  }

  function display(kind: CheckoutAddonKind): string {
    const option = addons[kind]?.options?.[index(kind)];
    if (!option) return "0";
    if (kind === "devices") return String(Number(option.extra_units || 0));
    return formatTrafficGb(option.total_units);
  }

  function name(kind: CheckoutAddonKind): string {
    return (kind === "premium_traffic" && premiumTitle) || t(`wa_co_addon_${kind}`);
  }

  function price(option: CheckoutAddonOption | undefined): string {
    if (isStarsPaymentMethod(method)) {
      const stars = Number(option?.stars_price || 0);
      return stars > 0 ? `${stars} ⭐` : "";
    }
    const money = Number(option?.price || 0);
    return money > 0 ? formatMoney(money, currency) : "";
  }

  function hint(kind: CheckoutAddonKind): string {
    const options = addons[kind]?.options || [];
    const current = price(options[index(kind)]);
    if (current) return t("wa_co_addon_extra", { price: current });
    const next = options.map(price).find(Boolean);
    return next ? t("wa_co_addon_from", { price: next }) : "";
  }
</script>

{#if rows.length}
  <div class="co-group co-addon-stepper">
    {#each rows as kind (kind)}
      {const at = $derived(index(kind))}
      {const count = $derived(addons[kind]?.options?.length || 0)}
      <div class="co-group-row co-stepper-row">
        <span class="co-option-main">
          <b>{name(kind)}</b>
          {#if hint(kind)}<span class="co-option-sub">{hint(kind)}</span>{/if}
        </span>
        <span class="co-stepper" role="group" aria-label={name(kind)}>
          <button
            type="button"
            class="co-stepper-button"
            aria-label={t("wa_co_less")}
            disabled={disabled || at <= 0}
            onclick={() => step(kind, -1)}><Minus size={16} /></button
          >
          <b class="co-stepper-value" aria-live="polite">{display(kind)}</b>
          <button
            type="button"
            class="co-stepper-button"
            aria-label={t("wa_co_more")}
            disabled={disabled || at >= count - 1}
            onclick={() => step(kind, 1)}><Plus size={16} /></button
          >
        </span>
      </div>
    {/each}
  </div>
  {#if disabled}
    <small class="checkout-addon-unavailable">{t("wa_checkout_addons_method_unavailable")}</small>
  {/if}
{/if}
