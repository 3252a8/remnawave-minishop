<script lang="ts">
  import { getTariffsStore } from "$lib/admin/context";
  import { Input, Sortable } from "$components/ui/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import {
    AdminButton,
    AdminSettingCard,
    AdminSettingsGroup,
  } from "$components/patterns/admin/index.js";
  import { Plus, Trash2 } from "$components/ui/icons.js";
  import type { TariffDraft, TariffsCatalog } from "$lib/admin/stores/tariffsStore";
  import {
    currencyPriceAriaLabel as formatCurrencyPriceAriaLabel,
    currencyPriceColumnLabel as formatCurrencyPriceColumnLabel,
    defaultCurrencyCode as getDefaultCurrencyCode,
    draftInputHandler,
    draftRowInputHandler,
    draftRowKey,
    moveDraftRowHandler,
    type DraftRow,
    type ReorderHandler,
    type TranslateFn,
  } from "./tariffEditorTabUtils.js";
  import TariffDeviceCheckoutSettings from "./TariffDeviceCheckoutSettings.svelte";

  let { at }: { at: TranslateFn } = $props();

  const tariffsStore = getTariffsStore();
  const tariffsState = $derived(tariffsStore);
  const tariffDraft: TariffDraft = $derived(tariffsState.tariffDraft);
  const tariffsCatalog: TariffsCatalog = $derived(tariffsState.tariffsCatalog);
  const defaultCurrencyCode = $derived(getDefaultCurrencyCode(tariffsCatalog));
  const currencyPriceColumnLabel = $derived(
    formatCurrencyPriceColumnLabel(at, defaultCurrencyCode)
  );
  const currencyPriceAriaLabel = $derived(formatCurrencyPriceAriaLabel(at, defaultCurrencyCode));
  const effectiveHwidDeviceLimit = $derived(
    tariffDraft.hwid_device_limit === "" || tariffDraft.hwid_device_limit == null
      ? Number(tariffsState.userHwidDeviceLimit || 0)
      : Number(tariffDraft.hwid_device_limit || 0)
  );
  const familyHint = $derived(
    [
      at(
        effectiveHwidDeviceLimit
          ? "tariff_hint_family_members"
          : "tariff_hint_family_members_unlimited"
      ),
      ...(Number(tariffDraft.monthly_gb || 0) ? [at("tariff_hint_family_members_traffic")] : []),
    ].join(" ")
  );
  const moveHwidRow: ReorderHandler = moveDraftRowHandler(tariffsStore, "hwidRows");

  function addHwidPackageRow(): void {
    tariffsStore.addDraftRow("hwidRows", {
      count: 1,
      traffic_bonus_gb: 0,
      price: "",
      stars: "",
    });
  }
</script>

<Tabs.Content value="hwid" class="admin-tabs-content">
  <AdminSettingsGroup
    title={at("tariff_device_access_group", {}, "Device access")}
    description={at(
      "tariff_device_access_group_hint",
      {},
      "The base simultaneous-device limit included in every subscription on this tariff."
    )}
  >
    <AdminSettingCard
      title={at("tariff_label_hwid", {}, "Device limit (HWID)")}
      description={at(
        "tariff_hint_hwid",
        {},
        "How many devices can use the subscription at the same time. Empty means use the .env value; 0 means unlimited"
      )}
    >
      <Input
        class="input"
        type="number"
        min="0"
        placeholder="5"
        value={tariffDraft.hwid_device_limit}
        oninput={draftInputHandler(tariffsStore, "hwid_device_limit")}
      />
    </AdminSettingCard>
    {#if tariffDraft.billing_model !== "traffic"}
      <AdminSettingCard title={at("tariff_label_family_members")} description={familyHint}>
        <Input
          class="input"
          type="number"
          min="0"
          max="50"
          placeholder="0"
          value={tariffDraft.family_members}
          oninput={draftInputHandler(tariffsStore, "family_members")}
        />
      </AdminSettingCard>
      {#if !effectiveHwidDeviceLimit && Number(tariffDraft.family_members || 0)}
        <AdminSettingCard
          title={at("tariff_label_family_member_devices")}
          description={at("tariff_hint_family_member_devices")}
        >
          <Input
            class="input"
            type="number"
            min="1"
            max="1000"
            value={tariffDraft.family_member_devices}
            oninput={draftInputHandler(tariffsStore, "family_member_devices")}
          />
        </AdminSettingCard>
      {/if}
    {/if}
  </AdminSettingsGroup>

  <TariffDeviceCheckoutSettings
    {at}
    baseUnits={effectiveHwidDeviceLimit}
    currencyCode={defaultCurrencyCode}
  />
  <section class="admin-editor-section">
    <header class="admin-editor-section-head">
      <div class="admin-editor-section-title">
        <strong>{at("tariff_hwid_packages_title", {}, "Extra device packages (HWID)")}</strong>
        <small
          >{at(
            "tariff_hwid_packages_subtitle",
            {},
            "Each package sets the device count, prices, and recurring monthly traffic bonus"
          )}</small
        >
      </div>
      <div class="admin-editor-section-actions">
        <AdminButton size="sm" onclick={addHwidPackageRow}
          ><Plus size={12} /> {at("tariff_btn_package", {}, "Package")}</AdminButton
        >
      </div>
    </header>
    {#if tariffDraft.hwidRows.length}
      <div class="admin-row-editor">
        <div class="admin-row-editor-line admin-row-editor-hwid admin-row-editor-header">
          <span></span>
          <span>{at("tariff_col_hwid_count", {}, "+ devices")}</span>
          <span>{at("tariff_col_hwid_traffic_bonus_gb", {}, "Monthly traffic, GB")}</span>
          <span>{currencyPriceColumnLabel}</span>
          <span>{at("tariff_col_price_stars_full", {}, "⭐ Stars")}</span>
          <span></span>
        </div>
        <Sortable
          items={tariffDraft.hwidRows}
          class="admin-row-editor-line admin-row-editor-hwid"
          getKey={draftRowKey}
          handleLabel={at("tariff_package_reorder", {}, "Drag to reorder")}
          onReorder={moveHwidRow}
        >
          {#snippet children(row: DraftRow, index: number)}
            <span class="admin-row-editor-mobile-label" aria-hidden="true"
              >{at("tariff_col_hwid_count", {}, "+ devices")}</span
            >
            <Input
              class="input"
              type="number"
              min="1"
              step="1"
              placeholder="1"
              value={row.count}
              oninput={draftRowInputHandler(tariffsStore, "hwidRows", index, "count")}
              aria-label={at(
                "tariff_label_hwid_count_full",
                {},
                "How many devices does this package add"
              )}
            />
            <span class="admin-row-editor-mobile-label" aria-hidden="true"
              >{at("tariff_col_hwid_traffic_bonus_gb", {}, "Monthly traffic, GB")}</span
            >
            <Input
              class="input"
              type="number"
              min="0"
              step="0.01"
              placeholder="0"
              value={row.traffic_bonus_gb ?? 0}
              oninput={draftRowInputHandler(tariffsStore, "hwidRows", index, "traffic_bonus_gb")}
              aria-label={at(
                "tariff_label_hwid_traffic_bonus_gb",
                {},
                "Extra monthly traffic granted by this package; 0 disables the bonus"
              )}
            />
            <span class="admin-row-editor-mobile-label" aria-hidden="true"
              >{currencyPriceColumnLabel}</span
            >
            <Input
              class="input"
              type="number"
              min="0"
              step="0.01"
              placeholder="99"
              value={row.price}
              oninput={draftRowInputHandler(tariffsStore, "hwidRows", index, "price")}
              aria-label={currencyPriceAriaLabel}
            />
            <span class="admin-row-editor-mobile-label" aria-hidden="true"
              >{at("tariff_col_price_stars_full", {}, "⭐ Stars")}</span
            >
            <Input
              class="input"
              type="number"
              min="0"
              step="1"
              placeholder="50"
              value={row.stars}
              oninput={draftRowInputHandler(tariffsStore, "hwidRows", index, "stars")}
              aria-label={at("tariff_label_price_stars", {}, "⭐ Stars")}
            />
            <AdminButton
              size="sm"
              variant="danger"
              onclick={() => tariffsStore.removeDraftRow("hwidRows", index)}
              aria-label={at("btn_delete", {}, "Delete")}><Trash2 size={13} /></AdminButton
            >
          {/snippet}
        </Sortable>
      </div>
    {/if}
  </section>
</Tabs.Content>
