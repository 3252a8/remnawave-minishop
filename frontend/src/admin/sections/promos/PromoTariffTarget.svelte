<script lang="ts">
  import { Checkbox } from "$components/ui/index.js";
  import { AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import type { components } from "$lib/api/openapi.generated";
  type Change = Partial<components["schemas"]["PromoUpdateBody"]>;
  let {
    at,
    items,
    value,
    onchange,
  }: {
    at: (key: string) => string;
    items: { value: string; label: string }[];
    value?: string | null;
    onchange: (patch: Change) => void;
  } = $props();
  const options = $derived([...items.filter((item) => item.value)]);
  function choose(key: string) {
    if (!key) {
      onchange({ target_tariff_key: null });
      return;
    }
    onchange({
      target_tariff_key: key,
      partner_id: null,
      partner_enabled: false,
      bonus_days: 0,
      regular_traffic_gb: 0,
      premium_traffic_gb: 0,
      discount_percent: null,
      duration_multiplier: null,
      traffic_multiplier: null,
      bonus_requires_payment: false,
      new_customers_only: false,
      applies_to: "all",
      min_subscription_months: null,
      min_subscription_days: null,
      subscription_tariff_key: null,
      exact_subscription_days: null,
      min_traffic_gb: null,
    });
  }
</script>

<div class={["admin-promo-effect-row", { "is-selected": Boolean(value) }]}>
  <Checkbox
    checked={Boolean(value)}
    disabled={!value && !options.length}
    ariaLabel={at("promo_target_tariff")}
    onCheckedChange={(checked) => choose(checked ? options[0]?.value || "" : "")}
  />
  <div class="admin-promo-effect-copy">
    <strong>{at("promo_target_tariff")}</strong>
    <small>{at("promo_target_hint")}</small>
    <span>{at("promo_target_exclusive")}</span>
  </div>
  <div class="admin-promo-effect-input">
    <AdminField label={at("promo_target_plan")}>
      <AdminSelect
        value={value || ""}
        items={options}
        disabled={!value}
        ariaLabel={at("promo_target_plan")}
        placeholder={at("promo_target_plan")}
        onValueChange={choose}
      />
    </AdminField>
  </div>
</div>
