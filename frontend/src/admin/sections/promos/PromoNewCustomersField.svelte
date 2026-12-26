<script lang="ts">
  import { AdminBadge, AdminField } from "$components/patterns/admin/index.js";
  import { Checkbox } from "$components/ui/index.js";

  type Props = {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    checked?: boolean;
    disabled?: boolean;
    dirty?: boolean;
    onChange: (checked: boolean) => void;
  };
  let { at, checked = false, disabled = false, dirty = false, onChange }: Props = $props();
</script>

<div class={["admin-promo-field-shell", { "is-dirty": dirty }]}>
  <AdminField
    label={at("promo_new_customers_only_label")}
    hint={at("promo_new_customers_only_hint")}
  >
    <label class="admin-promo-check-row">
      <Checkbox
        {checked}
        {disabled}
        ariaLabel={at("promo_new_customers_only")}
        onCheckedChange={onChange}
      />
      <span>{at("promo_new_customers_only")}</span>
    </label>
  </AdminField>
  {#if dirty}
    <AdminBadge variant="warning">{at("settings_badge_dirty")}</AdminBadge>
  {/if}
</div>
