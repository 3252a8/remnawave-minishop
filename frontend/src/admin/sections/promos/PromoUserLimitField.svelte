<script lang="ts">
  import { AdminBadge, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import { Input } from "$components/ui/index.js";

  type Props = {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    value?: number | null;
    dirty?: boolean;
    onChange: (value: number | null) => void;
  };
  let { at, value = 1, dirty = false, onChange }: Props = $props();
  let invalidInput = $state("");
  const mode = $derived(value === null ? "unlimited" : value === 1 ? "once" : "limited");
  const items = $derived([
    { value: "once", label: at("promo_user_limit_once") },
    { value: "limited", label: at("promo_user_limit_limited") },
    { value: "unlimited", label: at("unlimited") },
  ]);
</script>

<div class={["admin-promo-field-shell", { "is-dirty": dirty }]}>
  <AdminField label={at("promo_user_limit_label")}>
    <AdminSelect
      {items}
      value={mode}
      ariaLabel={at("promo_user_limit_label")}
      onValueChange={(next) => onChange(next === "unlimited" ? null : next === "once" ? 1 : 2)}
    />
  </AdminField>
  {#if dirty}
    <AdminBadge variant="warning">{at("settings_badge_dirty")}</AdminBadge>
  {/if}
</div>
{#if mode === "limited"}
  <div class={["admin-promo-field-shell", { "is-dirty": dirty }]}>
    <AdminField
      label={at("promo_user_limit_count")}
      hint={value === 0 ? at("promo_user_limit_invalid") : undefined}
    >
      <Input
        type="number"
        inputmode="numeric"
        min="2"
        max="2147483647"
        step="1"
        value={value || invalidInput}
        aria-invalid={value === 0}
        aria-label={at("promo_user_limit_count")}
        oninput={(event) => {
          const next = event.currentTarget.valueAsNumber;
          const valid = Number.isInteger(next) && next >= 2 && next <= 2147483647;
          invalidInput = valid ? "" : event.currentTarget.value;
          onChange(valid ? next : 0);
        }}
      />
    </AdminField>
  </div>
{/if}
