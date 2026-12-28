<script lang="ts">
  import { getTariffsStore } from "$lib/admin/context";
  import { Input } from "$components/ui/index.js";
  import { Tabs, Switch } from "$components/ui/primitives.js";
  import {
    AdminButton,
    AdminSelect,
    AdminSettingCard,
    AdminSettingsGroup,
  } from "$components/patterns/admin/index.js";
  import { X } from "$components/ui/icons.js";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import TariffAppearanceFields from "./TariffAppearanceFields.svelte";
  import { generateTariffAccessCode, normalizeUuidList } from "$lib/admin/tariffDraft";
  import { buildCheckoutMiniAppUrl, buildCheckoutUrl } from "$lib/webapp/deeplinks.js";
  import type { PanelSquad, TariffDraft, TariffsCatalog } from "$lib/admin/stores/tariffsStore";
  import {
    addableSquadOptions,
    addDraftSquad,
    conversionCurrencyLabel as formatConversionCurrencyLabel,
    defaultCurrencyCode as getDefaultCurrencyCode,
    draftInputHandler,
    panelSquadOptions as toPanelSquadOptions,
    type SelectOption,
    type TranslateFn,
  } from "./tariffEditorTabUtils.js";

  let { at, routePrefix = "" }: { at: TranslateFn; routePrefix?: string } = $props();

  const tariffsStore = getTariffsStore();
  const tariffsState = $derived(tariffsStore);
  const tariffDraft: TariffDraft = $derived(tariffsState.tariffDraft);
  const panelSquadsLoading = $derived(Boolean(tariffsState.panelSquadsLoading));
  const panelSquads: PanelSquad[] = $derived(tariffsState.panelSquads || []);
  const tariffsCatalog: TariffsCatalog = $derived(tariffsState.tariffsCatalog);
  const billingModelOptions: SelectOption[] = $derived([
    { value: "period", label: at("tariff_model_period_label", {}, "Period") },
    { value: "traffic", label: at("tariff_model_traffic_label", {}, "Traffic") },
  ]);
  const baseSquadOptions: SelectOption[] = $derived(
    addableSquadOptions(panelSquads, tariffDraft.squadUuids)
  );
  const externalSquadOptions = $derived.by(() => {
    const items = toPanelSquadOptions(tariffsState.externalSquads || []);
    const value = tariffDraft.externalSquadUuid;
    if (value && !items.some((item) => item.value === value)) items.push({ value, label: value });
    return [{ value: "inherit", label: at("tariff_external_inherit") }, ...items];
  });
  const defaultCurrencyCode = $derived(getDefaultCurrencyCode(tariffsCatalog));
  const conversionCurrencyLabel = $derived(formatConversionCurrencyLabel(at, defaultCurrencyCode));
  const dayConversionFields = $derived([
    { field: "day_conversion_from_cheaper", label: at("tariff_day_conversion_from_cheaper") },
    { field: "day_conversion_from_dearer", label: at("tariff_day_conversion_from_dearer") },
  ] as const);
  const tariffAccessCode = $derived(
    String(tariffDraft.accessCode || "")
      .trim()
      .toLowerCase()
  );
  const checkoutLink = $derived.by(() => {
    if (typeof window === "undefined" || (!tariffDraft.enabled && !tariffAccessCode)) return "";
    return buildCheckoutUrl({
      accessCode: tariffDraft.enabled ? "" : tariffAccessCode,
      origin: window.location.origin,
      plan: String(tariffDraft.key || ""),
      routePrefix,
    });
  });
  const checkoutMiniAppLink = $derived(
    !tariffDraft.enabled && !tariffAccessCode
      ? ""
      : buildCheckoutMiniAppUrl({
          accessCode: tariffDraft.enabled ? "" : tariffAccessCode,
          botUsername: tariffsState.botUsername,
          plan: String(tariffDraft.key || ""),
        })
  );
  const legacyKeysText = $derived(
    Array.isArray(tariffDraft.legacyKeys)
      ? tariffDraft.legacyKeys.join(", ")
      : String(tariffDraft.legacyKeys || "")
  );
  const billingModelDescription = $derived(
    `${at("tariff_model_period_label", {}, "Period")} — ${at(
      "tariff_model_period_desc",
      {},
      "the user buys a fixed period (1/3/12 months, etc.)"
    )}. ${at("tariff_model_traffic_label", {}, "Traffic")} — ${at(
      "tariff_model_traffic_desc",
      {},
      "the user buys gigabyte packages at a fixed price per GB"
    )}.`
  );

  function setDraftField(field: string, value: unknown): void {
    tariffsStore.updateDraftField(field, value);
  }

  function newTariffAccessCode(): string {
    const configuredCodes = (tariffsCatalog.tariffs || []).map((tariff) =>
      String((tariff as Record<string, unknown>).access_code || "")
    );
    return generateTariffAccessCode(configuredCodes);
  }

  function setTariffEnabled(value: boolean): void {
    setDraftField("enabled", value);
    if (value) setDraftField("accessCode", "");
  }

  function setLinkAccessEnabled(value: boolean): void {
    setDraftField("accessCode", value ? newTariffAccessCode() : "");
  }

  function setBillingModel(value: string): void {
    if (
      value === "period" &&
      tariffDraft.billing_model !== "period" &&
      !tariffDraft.traffic_limit_strategy
    ) {
      setDraftField("traffic_limit_strategy", "MONTH");
    }
    setDraftField("billing_model", value);
  }

  function addBaseSquad(value: string): void {
    addDraftSquad(tariffsStore, "squadUuids", value);
  }
</script>

<Tabs.Content value="general" class="admin-tabs-content">
  <AdminSettingsGroup
    title={at("tariff_group_identity", {}, "Tariff identity and state")}
    description={at(
      "tariff_group_identity_hint",
      {},
      "Stable identifiers and the sales model used by billing and existing subscriptions."
    )}
  >
    <AdminSettingCard
      title={at("tariff_label_key", {}, "Tariff key")}
      description={at(
        "tariff_hint_key",
        {},
        "Latin characters, no spaces. Used in payments and subscriptions; changing it after publication is not recommended"
      )}
    >
      <Input
        class="input"
        type="text"
        placeholder="standard"
        value={tariffDraft.key}
        oninput={draftInputHandler(tariffsStore, "key")}
      />
    </AdminSettingCard>

    <AdminSettingCard
      title={at("tariff_label_model", {}, "Billing model")}
      description={billingModelDescription}
    >
      <AdminSelect
        value={String(tariffDraft.billing_model || "period")}
        items={billingModelOptions}
        ariaLabel={at("tariff_label_model", {}, "Billing model")}
        onValueChange={setBillingModel}
      />
    </AdminSettingCard>

    <AdminSettingCard
      title={at("tariff_checkout_link_title", {}, "Tariff checkout link")}
      description={at(
        tariffDraft.enabled ? "tariff_checkout_link_hint" : "tariff_private_checkout_link_hint",
        {},
        tariffDraft.enabled
          ? "Opens this tariff in the public checkout flow before sign-in or registration."
          : "Hidden tariffs use a private hex link that can be revoked or regenerated."
      )}
    >
      <div class="tariff-setting-control-stack">
        {#each [{ value: checkoutLink, label: "tariff_checkout_link_browser", fallback: "Browser" }, { value: checkoutMiniAppLink, label: "tariff_checkout_link_miniapp", fallback: "Telegram Mini App" }] as link (link.label)}
          <div class="tariff-setting-control-stack">
            <span class="admin-muted">{at(link.label, {}, link.fallback)}</span>
            <CopyLinkField
              variant="admin"
              value={link.value}
              inputLabel={at(link.label, {}, link.fallback)}
              copyLabel={at("tariff_checkout_link_copy", {}, "Copy")}
              unavailableLabel={at("tariff_checkout_link_unavailable", {}, "Link unavailable")}
              oncopy={(value) =>
                tariffsStore.copyToClipboard(
                  value,
                  at("tariff_checkout_link_copied", {}, "Checkout link copied")
                )}
            />
          </div>
        {/each}
      </div>
    </AdminSettingCard>

    <AdminSettingCard
      title={at("tariff_label_legacy_keys", {}, "Previous tariff keys")}
      description={at(
        "tariff_hint_legacy_keys",
        {},
        "Old keys kept for pending payments and existing subscriptions. Separate multiple keys with commas"
      )}
    >
      <Input
        class="input"
        type="text"
        placeholder={at("tariff_placeholder_legacy_keys", {}, "old-key, legacy")}
        value={legacyKeysText}
        oninput={draftInputHandler(tariffsStore, "legacyKeys")}
      />
    </AdminSettingCard>

    <AdminSettingCard
      title={tariffDraft.enabled
        ? at("tariff_visible", {}, "Tariff is visible in the storefront")
        : at("tariff_hidden", {}, "Tariff is hidden from users")}
      description={at(
        "tariff_enabled_hint",
        {},
        "A disabled tariff is hidden from the bot/Mini App, but active subscriptions on it keep working"
      )}
    >
      <div class="admin-setting-switch">
        <Switch.Root
          aria-label={at("tariff_enabled", {}, "Tariff enabled")}
          checked={tariffDraft.enabled}
          onCheckedChange={setTariffEnabled}
          class="admin-switch-root"
        >
          <Switch.Thumb class="admin-switch-thumb" />
        </Switch.Root>
        <span>
          {tariffDraft.enabled ? at("enabled", {}, "Enabled") : at("disabled", {}, "Disabled")}
        </span>
      </div>
    </AdminSettingCard>

    {#if !tariffDraft.enabled}
      <AdminSettingCard
        title={at("tariff_link_access_title", {}, "Private link access")}
        description={at(
          "tariff_link_access_hint",
          {},
          "People with the unique link can buy this tariff. It remains hidden from the storefront and tariff change lists."
        )}
      >
        <div class="admin-setting-switch">
          <Switch.Root
            aria-label={at("tariff_link_access_title", {}, "Private link access")}
            checked={Boolean(tariffAccessCode)}
            onCheckedChange={setLinkAccessEnabled}
            class="admin-switch-root"
          >
            <Switch.Thumb class="admin-switch-thumb" />
          </Switch.Root>
          <span>
            {tariffAccessCode
              ? at("tariff_link_access_enabled", {}, "Anyone with the link")
              : at("tariff_link_access_disabled", {}, "Administrator assignment only")}
          </span>
          {#if tariffAccessCode}
            <AdminButton size="sm" variant="ghost" onclick={() => setLinkAccessEnabled(true)}>
              {at("tariff_link_access_regenerate", {}, "Regenerate link")}
            </AdminButton>
          {/if}
        </div>
      </AdminSettingCard>
    {/if}

    {#if tariffDraft.billing_model === "traffic"}
      <AdminSettingCard
        title={conversionCurrencyLabel}
        description={at(
          "tariff_hint_conversion",
          {},
          "This rate converts the remaining subscription period to gigabytes when a user switches from Period to Traffic"
        )}
      >
        <Input
          class="input"
          type="number"
          min="0"
          step="0.01"
          placeholder="20"
          value={tariffDraft.conversion_rate_rub_per_gb}
          oninput={draftInputHandler(tariffsStore, "conversion_rate_rub_per_gb")}
        />
      </AdminSettingCard>
    {:else}
      {#each dayConversionFields as { field, label } (field)}
        <AdminSettingCard title={label} description={at("tariff_day_conversion_hint")}>
          <Input
            class="input"
            type="number"
            min="0"
            step="any"
            value={tariffDraft[field]}
            aria-label={label}
            oninput={draftInputHandler(tariffsStore, field)}
          />
        </AdminSettingCard>
      {/each}
    {/if}
  </AdminSettingsGroup>

  <AdminSettingsGroup
    title={at("tariff_group_presentation", {}, "Names and descriptions")}
    description={at(
      "tariff_group_presentation_hint",
      {},
      "Localized storefront copy shown to customers."
    )}
  >
    <AdminSettingCard title={at("tariff_label_name_ru", {}, "Name - RU")}>
      <Input
        class="input"
        type="text"
        placeholder={at("tariff_placeholder_name_ru", {}, "Standard")}
        value={tariffDraft.nameRu}
        oninput={draftInputHandler(tariffsStore, "nameRu")}
      />
    </AdminSettingCard>
    <AdminSettingCard title={at("tariff_label_name_en", {}, "Name - EN")}>
      <Input
        class="input"
        type="text"
        placeholder={at("tariff_placeholder_name_en", {}, "Standard")}
        value={tariffDraft.nameEn}
        oninput={draftInputHandler(tariffsStore, "nameEn")}
      />
    </AdminSettingCard>

    <AdminSettingCard title={at("tariff_label_desc_ru", {}, "Description - RU")}>
      <Input
        class="input"
        type="text"
        placeholder={at("tariff_placeholder_desc_ru", {}, "Base server pool")}
        value={tariffDraft.descriptionRu}
        oninput={draftInputHandler(tariffsStore, "descriptionRu")}
      />
    </AdminSettingCard>
    <AdminSettingCard title={at("tariff_label_desc_en", {}, "Description - EN")}>
      <Input
        class="input"
        type="text"
        placeholder={at("tariff_placeholder_desc_en", {}, "Base server pool")}
        value={tariffDraft.descriptionEn}
        oninput={draftInputHandler(tariffsStore, "descriptionEn")}
      />
    </AdminSettingCard>
  </AdminSettingsGroup>

  <AdminSettingsGroup title={at("tariff_group_look")} description={at("tariff_group_look_hint")}>
    <TariffAppearanceFields
      {at}
      value={tariffDraft.appearance}
      onchange={(value) => tariffsStore.updateDraftField("appearance", value)}
    />
  </AdminSettingsGroup>

  <AdminSettingsGroup
    title={at("tariff_group_access", {}, "Base access")}
    description={at(
      "tariff_group_access_hint",
      {},
      "Remnawave resources assigned to every subscription on this tariff."
    )}
  >
    <AdminSettingCard title={at("tariff_external_label")} description={at("tariff_external_hint")}>
      <AdminSelect
        value={tariffDraft.externalSquadUuid || "inherit"}
        items={externalSquadOptions}
        ariaLabel={at("tariff_external_label")}
        onValueChange={(value) =>
          setDraftField("externalSquadUuid", value === "inherit" ? "" : value)}
      />
    </AdminSettingCard>
    <AdminSettingCard
      title={at("tariff_label_squads", {}, "Internal squads")}
      description={panelSquadsLoading
        ? at("loading_squads", {}, "Loading list from panel...")
        : at(
            "tariff_hint_squads",
            {},
            "Remnawave squads this tariff connects the user to. Select one or more"
          )}
      alignStart
    >
      <div class="tariff-setting-control-stack">
        <AdminSelect
          bind:value={tariffsStore.selectedBaseSquad}
          items={baseSquadOptions}
          disabled={!baseSquadOptions.length}
          placeholder={at("btn_add_squad", {}, "Add squad")}
          ariaLabel={at("btn_add_squad", {}, "Add squad")}
          onValueChange={addBaseSquad}
        />
        <div class="admin-chip-list">
          {#each normalizeUuidList(tariffDraft.squadUuids) as uuid (uuid)}
            <button
              type="button"
              class="admin-chip"
              onclick={() => tariffsStore.removeSquadFromDraft("squadUuids", uuid)}
            >
              {tariffsStore.squadLabel(uuid)}
              <X size={12} />
            </button>
          {/each}
        </div>
      </div>
    </AdminSettingCard>
  </AdminSettingsGroup>
</Tabs.Content>

<style>
  .tariff-setting-control-stack {
    display: grid;
    gap: 8px;
    width: 100%;
    min-width: 0;
  }
</style>
