<script lang="ts">
  import { AdminBadge } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import type { AdminSettingField } from "$lib/admin/settingsSections";

  type Props = {
    at: TranslateFn;
    fields: AdminSettingField[];
    valueFor: (field: AdminSettingField) => unknown;
    balanceEnabled: boolean;
  };

  let { at, fields, valueFor, balanceEnabled }: Props = $props();
  const toggle = $derived(fields.find((field) => field.key.endsWith("_ENABLED")));
  const enabled = $derived(Boolean(toggle && valueFor(toggle)));
  const hasTerms = $derived(
    fields.some(
      (field) =>
        !field.key.endsWith("_ENABLED") &&
        (!field.key.endsWith("_BALANCE_MINOR") || balanceEnabled) &&
        Number(valueFor(field)) > 0
    )
  );
</script>

{#if toggle}
  <div>
    <AdminBadge variant={!enabled ? "muted" : hasTerms ? "success" : "warning"}>
      {at(
        !enabled
          ? "settings_link_reward_off"
          : hasTerms
            ? "settings_link_reward_configured"
            : "settings_link_reward_empty"
      )}
    </AdminBadge>
  </div>
{/if}
