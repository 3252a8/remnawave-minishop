<script lang="ts">
  import type { Snippet } from "svelte";
  import { paymentSettingImage } from "$lib/webapp/paymentIconImage";
  import { ColorInput, FileInput, Input, Textarea } from "$components/ui/index.js";
  import { Eye, EyeOff, FileText, RotateCcw, Undo2, X } from "$components/ui/icons.js";
  import { Switch } from "$components/ui/primitives.js";
  import { AdminButton, AdminCombobox, AdminSelect } from "$components/patterns/admin/index.js";
  import MaintenanceAppearanceField from "$lib/admin/components/MaintenanceAppearanceField.svelte";
  import {
    isSettingsLink,
    settingsFieldAnchorKey,
    type AdminSettingField,
  } from "$lib/admin/settingsSections";
  import { currencyChoices, languageChoices } from "$lib/admin/settingsChoices";
  import { isDurationSetting } from "$lib/admin/settingsDuration";
  import { getSettingsPage } from "./settingsPage.svelte";
  import DurationField from "./DurationField.svelte";
  import MinorMoneyField from "./MinorMoneyField.svelte";
  import PanelSquadField from "./PanelSquadField.svelte";
  import PaymentMethodsOrderField from "./PaymentMethodsOrderField.svelte";
  import RequiredChannelDiagnostic from "./RequiredChannelDiagnostic.svelte";

  // One setting: its name, the control of its type and the way back: «Undo» drops a change
  // that is not saved, «Reset to .env» the value saved in the panel.
  let {
    field,
    label: ownLabel,
    hint: ownHint,
    note,
  }: {
    field: AdminSettingField;
    label?: string;
    /** Another explanation, or none when the card already says it. */
    hint?: string;
    /** Under the row: why the setting does not work yet. */
    note?: Snippet;
  } = $props();

  const page = getSettingsPage();
  const tools = page.tools;
  const at = $derived(tools.at);

  const WIDE = new Set([
    "SERVER_STATUS_MAINTENANCE_APPEARANCE_JSON",
    "SUBSCRIPTION_GRACE_APPEARANCE_JSON",
    "PAYMENT_METHODS_ORDER",
  ]);
  const SQUADS = new Set([
    "USER_SQUAD_UUIDS",
    "USER_EXTERNAL_SQUAD_UUID",
    "SUBSCRIPTION_GRACE_INTERNAL_UUID",
    "SUBSCRIPTION_GRACE_EXTERNAL_UUID",
  ]);
  const SMTP = ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL"];

  const key = $derived(field.key);
  const label = $derived(ownLabel ?? tools.label(field));
  const hint = $derived(ownHint ?? tools.description(field));
  const change = $derived(tools.dirty(key));
  const overridden = $derived(tools.overridden(field));
  const link = $derived(isSettingsLink(field));
  const isSwitch = $derived(field.type === "bool" || key === "SUBSCRIPTION_LINK_MODE");
  const typedSecret = $derived(
    Boolean(field.secret && !change?.deleted && String(change?.value ?? ""))
  );
  const revealed = $derived(typedSecret && tools.revealed(key));
  const needsEmail = $derived(
    key === "CHECKOUT_VERIFIED_EMAIL_REQUIRED" &&
      !tools.value(field) &&
      !SMTP.every(tools.configured)
  );
  const needsSquad = $derived(
    key === "SUBSCRIPTION_GRACE_INTERNAL_UUID" &&
      tools.configured("SUBSCRIPTION_GRACE_ENABLED") &&
      !tools.configured(key)
  );
  const source = $derived(
    change?.deleted || !(change || overridden)
      ? at("settings_source_short_env", {}, "from .env")
      : at("settings_source_short_panel", {}, "set in the panel")
  );
  const iconName = $derived(
    field.type === "icon" ? String(tools.value(field) || field.placeholder || "").trim() : ""
  );
</script>

<div
  class={[
    "admin-setting setting-line",
    {
      "admin-setting--full-width": WIDE.has(key),
      "is-switch": isSwitch,
      "is-changed": Boolean(change),
      "has-back": Boolean(change || overridden),
      "is-search-highlighted": page.highlighted === key,
    },
  ]}
  data-settings-anchor={settingsFieldAnchorKey(key)}
  tabindex="-1"
>
  <div class="admin-setting-meta">
    <strong>{label}</strong>
    {#if hint}<small>{hint}</small>{/if}
    {#if page.showKeys}<span class="setting-line-key"><code>{key}</code> · {source}</span>{/if}
    {#if key === "REQUIRED_CHANNEL_ID"}
      <RequiredChannelDiagnostic
        {at}
        currentLang={page.language}
        diagnostics={tools.store.requiredChannelDiagnostics}
        changed={Boolean(change)}
      />
    {/if}
    {#if needsSquad}
      <small class="setting-line-warning" role="status">{at("settings_grace_squad_required")}</small
      >
    {/if}
    {#if needsEmail}
      <small class="setting-line-warning">{at("settings_login_email_setup_title")}</small>
    {/if}
    {@render note?.()}
  </div>
  {#if change || overridden}
    <AdminButton
      size="sm"
      variant="ghost"
      class="setting-line-back"
      data-setting-back={change ? "undo" : "env"}
      title={at(change ? "settings_undo_hint" : "settings_as_env_hint")}
      aria-label={at(change ? "settings_undo_named" : "settings_as_env_named", { name: label })}
      onclick={() => (change ? tools.undo(field) : tools.reset(field))}
    >
      {#if change}<Undo2 size={14} aria-hidden="true" />{:else}<RotateCcw
          size={13}
          aria-hidden="true"
        />{/if}
      <span class="setting-line-back-label"
        >{change ? at("settings_undo") : at("settings_as_env")}</span
      >
    </AdminButton>
  {/if}
  <div class="admin-setting-control">
    {#if WIDE.has(key) && key !== "PAYMENT_METHODS_ORDER"}
      <MaintenanceAppearanceField
        {at}
        value={tools.value(field)}
        onchange={(value) => tools.set(field, value)}
      />
    {:else if SQUADS.has(key)}
      <PanelSquadField
        fieldKey={key}
        {label}
        emptyLabel={at("panel_squad_none")}
        value={tools.textValue(field)}
        onchange={(value) => tools.set(field, value)}
      />
    {:else if isSwitch}
      <Switch.Root
        aria-label={label}
        disabled={needsEmail}
        checked={Boolean(tools.value(field))}
        onCheckedChange={(checked) => tools.setBool(field, checked)}
        class="admin-switch-root"
      >
        <Switch.Thumb class="admin-switch-thumb" />
      </Switch.Root>
    {:else if field.type === "color"}
      <ColorInput
        class="admin-color"
        translate={at}
        value={tools.textValue(field) || "#00fe7a"}
        ariaLabel={label}
        oninput={tools.input(field)}
      />
      <Input
        class="input"
        type="text"
        aria-label={label}
        value={tools.inputValue(field)}
        oninput={tools.input(field)}
      />
    {:else if field.type === "icon"}
      {const image = $derived(paymentSettingImage(iconName, field.provider_logo_url))}
      {const Icon = $derived(page.icon(iconName))}
      <AdminButton
        class="admin-icon-picker-trigger"
        aria-label={`${label}: ${page.iconLabel(field)}`}
        onclick={() => page.pickIcon(field)}
      >
        {#if image}<img src={image} alt="" width="16" height="16" />{:else if Icon}<Icon
            size={16}
          />{/if}
        <span>{page.iconLabel(field)}</span>
      </AdminButton>
    {:else if key === "PAYMENT_METHODS_ORDER" && field.payment_method_options?.length}
      <PaymentMethodsOrderField
        value={tools.textValue(field)}
        options={field.payment_method_options}
        onValueChange={(value) => tools.set(field, value)}
      />
    {:else if key === "DEFAULT_LANGUAGE"}
      <AdminSelect
        class="admin-setting-select"
        value={tools.textValue(field)}
        items={languageChoices(page.languages, tools.textValue(field))}
        ariaLabel={label}
        onValueChange={(value) => tools.set(field, value)}
      />
    {:else if key === "DEFAULT_CURRENCY_SYMBOL"}
      <AdminCombobox
        class="admin-setting-select"
        value={tools.textValue(field)}
        items={currencyChoices(page.language)}
        codes
        ariaLabel={label}
        placeholder={tools.placeholder(field)}
        emptyMessage={at("settings_currency_own")}
        onValueChange={(value) => tools.set(field, value)}
      />
    {:else if field.choices?.length}
      <AdminSelect
        class="admin-setting-select"
        value={tools.textValue(field)}
        items={tools.choices(field)}
        ariaLabel={label}
        placeholder={tools.placeholder(field) || at("select", {}, "Select")}
        onValueChange={(value) => tools.set(field, value)}
      />
    {:else if field.money_minor}
      <MinorMoneyField
        value={tools.inputValue(field)}
        currency={field.currency}
        min={field.min}
        max={field.max}
        ariaLabel={label}
        placeholder={tools.placeholder(field)}
        onValueChange={(minor) => tools.set(field, minor)}
      />
    {:else if isDurationSetting(field)}
      <DurationField
        {at}
        {label}
        value={tools.inputValue(field)}
        fallback={field.default}
        onchange={(seconds) => tools.set(field, seconds)}
      />
    {:else if field.type === "int" || field.type === "float"}
      <Input
        class="input"
        type="number"
        aria-label={label}
        step={field.type === "float" ? "0.1" : "1"}
        min={field.min ?? undefined}
        max={field.max ?? undefined}
        placeholder={tools.placeholder(field)}
        value={tools.inputValue(field)}
        oninput={tools.input(field)}
      />
    {:else if field.type === "text" || link}
      <Textarea
        class={link ? "admin-setting-textarea admin-setting-link" : "admin-setting-textarea"}
        rows={link ? 2 : 4}
        inputmode={link ? "url" : undefined}
        spellcheck={link ? false : undefined}
        ariaLabel={label}
        placeholder={tools.placeholder(field)}
        value={tools.textValue(field)}
        oninput={tools.input(field)}
      />
    {:else if field.type === "json"}
      <div class="admin-json-toolbar">
        <FileInput
          id={`json-file-${key}`}
          class="admin-json-file-input"
          accept="application/json,.json"
          onchange={(event: Event) => void tools.readJson(field, event)}
        />
        <label
          class="admin-btn admin-btn-sm admin-btn-ghost admin-json-upload"
          for={`json-file-${key}`}
        >
          <FileText size={13} />
          {at("settings_json_upload", {}, "Load .json")}
        </label>
        {#if tools.value(field)}
          <AdminButton size="sm" variant="ghost" onclick={() => tools.set(field, "")}>
            <X size={12} />
            {at("clear", {}, "Clear")}
          </AdminButton>
        {/if}
      </div>
      <Textarea
        class="admin-setting-textarea admin-setting-json-textarea"
        rows={10}
        spellcheck="false"
        ariaLabel={label}
        placeholder={tools.placeholder(field)}
        value={tools.textValue(field)}
        oninput={tools.input(field)}
      />
    {:else if field.secret}
      <Input
        class="input"
        type={revealed ? "text" : "password"}
        aria-label={label}
        placeholder={tools.secretPlaceholder(field)}
        autocomplete="off"
        value={tools.inputValue(field)}
        oninput={tools.input(field)}
      />
      {#if typedSecret}
        <AdminButton
          size="sm"
          variant="ghost"
          aria-label={revealed ? at("hide", {}, "Hide") : at("show", {}, "Show")}
          onclick={() => tools.toggleRevealed(key)}
        >
          {#if revealed}<EyeOff size={13} />{:else}<Eye size={13} />{/if}
        </AdminButton>
      {/if}
    {:else}
      <Input
        class="input"
        type="text"
        aria-label={label}
        placeholder={tools.placeholder(field)}
        value={tools.inputValue(field)}
        oninput={tools.input(field)}
      />
    {/if}
  </div>
</div>
