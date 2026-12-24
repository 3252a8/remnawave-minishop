<script lang="ts">
  import { onMount } from "svelte";
  import { AdminButton, AdminCombobox, AdminField } from "$components/patterns/admin/index.js";
  import { Checkbox, Switch } from "$components/ui/index.js";
  type Item = { value: string; label: string };
  let {
    at,
    partnerId,
    discount,
    enabled,
    disabled = false,
    search,
    onchange,
  }: {
    at: (key: string) => string;
    partnerId?: number | null;
    discount?: number | null;
    enabled?: boolean | null;
    disabled?: boolean;
    search: (query: string) => Promise<Item[]>;
    onchange: (value: {
      partner_id?: number | null;
      partner_enabled: boolean;
      discount_percent?: number;
    }) => void;
  } = $props();
  let partners = $state<Item[]>([]);
  let assigning = $state(false);
  let loading = $state(false);
  let failed = $state(false);
  let generation = 0;
  let selected = $state<Item | null>(null);
  const options = $derived(
    partnerId && !partners.some((item) => item.value === String(partnerId))
      ? [
          {
            value: String(partnerId),
            label: selected?.value === String(partnerId) ? selected.label : "#" + partnerId,
          },
          ...partners,
        ]
      : partners
  );
  async function load(query: string) {
    const token = ++generation;
    failed = false;
    loading = true;
    try {
      const result = await search(query);
      if (token === generation) partners = result;
    } catch {
      if (token === generation) failed = true;
    } finally {
      if (token === generation) loading = false;
    }
  }
  onMount(() => {
    void load("");
    return () => {
      generation++;
    };
  });
  function choose(value: string) {
    selected = options.find((item) => item.value === value) ?? null;
    onchange({
      partner_id: Number(value) || null,
      partner_enabled: Boolean(value),
      ...(value && !discount ? { discount_percent: 10 } : {}),
    });
  }
</script>

<div
  class={[
    "admin-promo-effect-row partner-assignment",
    { "is-disabled": disabled, "is-selected": Boolean(partnerId) || (assigning && !disabled) },
  ]}
>
  <Checkbox
    checked={!disabled && (Boolean(partnerId) || assigning)}
    {disabled}
    ariaLabel={at("promo_partner_label")}
    onCheckedChange={(checked) => {
      assigning = checked;
      if (!checked) choose("");
    }}
  />
  <div class="admin-promo-effect-copy">
    <strong>{at("promo_partner_label")}</strong>
    <small>{at("promo_partner_hint")}</small>
  </div>
  <div class="admin-promo-effect-input">
    <AdminField label={at("promo_partner_placeholder")}>
      <AdminCombobox
        value={partnerId ? String(partnerId) : ""}
        items={options}
        ariaLabel={at("promo_partner_label")}
        placeholder={at("promo_partner_placeholder")}
        emptyMessage={at("promo_partner_empty")}
        loadingMessage={at("loading")}
        {loading}
        disabled={disabled || (!partnerId && !assigning)}
        onValueChange={choose}
        onInputChange={(q) => void load(q)}
      />
    </AdminField>
    {#if partnerId}
      <label class="partner-switch">
        <Switch.Root
          checked={Boolean(enabled)}
          {disabled}
          onCheckedChange={(checked) => onchange({ partner_enabled: checked })}
          class="admin-switch-root"><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
        >
        <span>{at("promo_partner_enabled")}</span>
      </label>
    {/if}
    {#if failed}<AdminButton size="sm" onclick={() => void load("")}>{at("retry")}</AdminButton
      >{/if}
  </div>
</div>

<style>
  .partner-assignment {
    grid-template-columns: auto minmax(0, 1fr);
    align-items: start;
  }
  .partner-assignment .admin-promo-effect-input {
    display: grid;
    grid-column: 2;
    gap: 10px;
  }
  .partner-switch {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 28px;
    font-size: 13px;
    cursor: pointer;
  }
</style>
