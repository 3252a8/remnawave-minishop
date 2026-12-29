<script lang="ts">
  import { ExternalLink } from "$components/ui/icons.js";
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import { copyTextToClipboard } from "$lib/webapp/clipboard.js";
  import { createPreviewSize } from "$lib/builder/previewSize.svelte";
  import {
    adminOnlyOf,
    buttonAudience,
    buttonStep,
    providerEnabled,
    resolveProviderStep,
    type PaymentButton,
    type PaymentProvider,
  } from "$lib/admin/settingsPayments";
  import {
    groupProviderInfo,
    groupWebhook,
    settingsFieldAnchorKey,
    type AdminSettingField,
  } from "$lib/admin/settingsSections";
  import { adminLocaleKey } from "$lib/admin/settingsFieldTools.svelte";
  import BuilderRail, { type BuilderRailItem } from "../../builder/BuilderRail.svelte";
  import BuilderSegmented from "../../builder/BuilderSegmented.svelte";
  import BuilderShell from "../../builder/BuilderShell.svelte";
  import SettingRow from "./SettingRow.svelte";
  import SettingsCard from "./SettingsCard.svelte";
  import SettingsChanges from "./SettingsChanges.svelte";
  import SettingsPreview from "./SettingsPreview.svelte";
  import { stepIcon, stepName, type ShownPayment } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // One payment system in the editors' shell: how it is connected, each button the customer
  // may see, then what the reports take. The changes are the page's own: leaving keeps them.
  let {
    provider,
    step: askedStep,
    broken,
    paymentsFor,
    saving,
    onstep,
    onleave,
    onsave,
    onjump,
  }: {
    provider: PaymentProvider;
    step?: string;
    broken: boolean;
    /** What the customer sees now, for the preview. */
    paymentsFor: (language: string) => readonly ShownPayment[];
    saving: boolean;
    onstep: (step: string) => void;
    onleave: () => void;
    onsave: () => void;
    onjump: (key: string) => void;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  let aside = $state<HTMLElement | null>(null);
  let previewOpen = $state(false);
  let wordsLanguage = $derived<string>(page.language.toLowerCase().startsWith("en") ? "en" : "ru");
  let copied = $state(false);
  const size = createPreviewSize(() => aside);

  const step = $derived(resolveProviderStep(provider, askedStep));
  const button = $derived(provider.buttons.find((item) => buttonStep(provider, item) === step));
  const enabled = $derived(providerEnabled(provider, tools.value));
  const connectionFields = $derived([...provider.connection, ...provider.rare]);
  const allFields = $derived([
    ...(provider.toggle ? [provider.toggle] : []),
    ...connectionFields,
    ...provider.accounting,
    ...provider.buttons.flatMap(buttonFields),
  ]);
  const webhook = $derived(groupWebhook(allFields));
  const site = $derived(groupProviderInfo(allFields)?.infoUrl || "");
  const changed = $derived(allFields.filter((field) => tools.dirty(field.key)).length);

  function buttonFields(item: PaymentButton): AdminSettingField[] {
    return [item.toggle, item.adminOnly, ...item.fields, ...Object.values(item.labels)].flatMap(
      (field) => (field ? [field] : [])
    );
  }
  function buttonLine(item: PaymentButton): string {
    const lines = {
      all: "settings_payment_shown",
      admins: "settings_payment_admins",
      none: "settings_payment_hidden",
    };
    return at(lines[buttonAudience(provider, item, tools.value)]);
  }
  // A button turned on for customers is off as an administrators' one, and the other way.
  const publicField = $derived(
    button?.toggle ?? (button?.adminOnly ? button.adminOnly && provider.toggle : undefined)
  );
  const adminField = $derived(button && adminOnlyOf(provider, button));
  const audience = $derived(
    publicField && tools.value(publicField)
      ? "all"
      : adminField && tools.value(adminField)
        ? "admins"
        : "none"
  );
  function chooseAudience(next: string): void {
    if (publicField) tools.setBool(publicField, next === "all");
    if (adminField) tools.setBool(adminField, next === "admins");
  }
  const railItem = (id: string, line: string, tone?: "error"): BuilderRailItem => ({
    id,
    name: stepName(at, id),
    line,
    icon: stepIcon(id),
    tone,
  });
  const steps = $derived([
    {
      items: [
        broken
          ? railItem("connection", at("settings_payment_not_configured"), "error")
          : railItem("connection", at(enabled ? "enabled" : "disabled")),
      ],
    },
    {
      heading: at("settings_payment_buttons"),
      items: provider.buttons.map((item) => railItem(buttonStep(provider, item), buttonLine(item))),
    },
    ...(provider.accounting.length
      ? [
          {
            heading: at("settings_payment_accounting"),
            items: [railItem("accounting", at("settings_payment_accounting_line"))],
          },
        ]
      : []),
  ]);

  const words = $derived.by((): [AdminSettingField, string][] => {
    if (!button) return [];
    const code = wordsLanguage === "en" ? "en" : "ru";
    const { labels } = button;
    return (
      [
        [labels[`webapp-${code}`], at("settings_payment_label_webapp")],
        [labels.icon, at("settings_payment_icon")],
        [labels[`telegram-${code}`], at("settings_payment_label_telegram")],
        [labels.emoji, at("settings_payment_emoji")],
      ] as [AdminSettingField | undefined, string][]
    ).flatMap(([field, name]) => (field ? [[field, name]] : []));
  });

  function go(next: string): void {
    onstep(next);
    document.querySelector(".cb-editor-middle")?.scrollTo({ top: 0 });
  }
  // The search leads to words of the other language too.
  $effect(() => {
    if (/_LABEL_EN$/.test(page.highlighted)) wordsLanguage = "en";
    else if (/_LABEL_RU$/.test(page.highlighted)) wordsLanguage = "ru";
  });
</script>

<svelte:window onkeydowncapture={size.closeLarge} />

<BuilderShell
  {at}
  open
  ready
  title={provider.id}
  status={changed ? at("settings_changed_count", { count: changed }) : ""}
  dirty={false}
  backLabel={at("settings_payment_back")}
  previewLabel={at("settings_preview")}
  leave={{ title: "", text: "", stay: "", discard: "" }}
  beside={size.beside}
  previewMode={size.large && size.beside ? "large" : size.wide ? "wide" : undefined}
  bind:previewOpen
  bind:aside
  attributes={{ "data-provider-editor": provider.id, "data-step": step }}
  {onleave}
>
  {#snippet actions()}
    <SettingsChanges {onjump} />
    <AdminButton
      class="cb-head-button"
      variant="primary"
      data-save-settings
      disabled={!Object.keys(tools.store.settingsDirty).length || saving}
      onclick={onsave}
      >{saving ? at("saving", {}, "Saving...") : at("save", {}, "Save")}</AdminButton
    >
  {/snippet}
  {#snippet rail()}
    <BuilderRail
      label={at("settings_payment_steps")}
      groups={steps}
      current={step}
      compact={size.wide}
      onselect={go}
    />
  {/snippet}
  {#snippet main()}
    <div class="cb-editor-middle settings-main" tabindex="-1">
      <div class="cb-screen-head">
        <h2>{stepName(at, step)}</h2>
        {#if step === "connection" && site}
          <a class="admin-btn admin-btn-md" href={site} target="_blank" rel="noreferrer noopener"
            ><ExternalLink size={14} />{at("settings_payment_site")}</a
          >
        {/if}
      </div>
      {#if step === "connection"}
        {#if provider.toggle}
          <section class="settings-card">
            <SettingRow
              field={provider.toggle}
              label={at("settings_payment_accept", { name: provider.id })}
              hint=""
            />
          </section>
        {/if}
        {#if webhook}
          <section class="settings-card">
            <header class="settings-card-head">
              <h3>{at("settings_payment_webhook")}</h3>
            </header>
            <div class="payment-webhook">
              {#if webhook.url}
                <CopyLinkField
                  variant="admin"
                  value={webhook.url}
                  inputLabel={at("settings_provider_webhook_url", {}, "Webhook URL")}
                  copyLabel={at(copied ? "copied" : "copy", {}, "Copy")}
                  {copied}
                  stackOnPhone
                  oncopy={async (value) => (copied = await copyTextToClipboard(value))}
                />
              {/if}
              <p>
                {webhook.url
                  ? at(
                      adminLocaleKey(webhook.hintI18nKey || "settings_provider_webhook_url_hint"),
                      {},
                      webhook.hintFallback
                    )
                  : at("settings_provider_webhook_base_missing", { path: webhook.path })}
              </p>
            </div>
          </section>
        {/if}
        {#if connectionFields.length}
          <SettingsCard
            id={`provider-${provider.id}`}
            title={at("settings_payment_keys")}
            fields={provider.connection}
            rare={provider.rare}
          />
        {/if}
      {:else if step === "accounting"}
        <SettingsCard id={`accounting-${provider.id}`} fields={provider.accounting} />
      {:else if button}
        {#if publicField && adminField}
          <section class="settings-card">
            <div
              class="admin-setting setting-line"
              data-settings-anchor={settingsFieldAnchorKey(publicField.key)}
              tabindex="-1"
            >
              <div class="admin-setting-meta">
                <strong>{at("settings_payment_audience")}</strong>
                {#if provider.toggle && publicField !== provider.toggle && !tools.value(provider.toggle)}
                  <small class="setting-line-warning"
                    >{at("settings_payment_account_off", { name: provider.id })}</small
                  >
                {/if}
                {#if page.showKeys}<span class="setting-line-key"
                    ><code>{publicField.key}</code> · <code>{adminField.key}</code></span
                  >{/if}
              </div>
              <div
                class="admin-setting-control"
                data-settings-anchor={settingsFieldAnchorKey(adminField.key)}
              >
                <AdminSelect
                  class="admin-setting-select"
                  ariaLabel={at("settings_payment_audience")}
                  value={audience}
                  items={(["all", "admins", "none"] as const).map((value) => ({
                    value,
                    label: at(`settings_payment_audience_${value}`),
                  }))}
                  onValueChange={chooseAudience}
                />
              </div>
            </div>
          </section>
        {:else if publicField}
          <section class="settings-card">
            <SettingRow field={publicField} label={at("settings_payment_show")} hint="" />
          </section>
        {/if}
        {#if words.length}
          <section class="settings-card">
            <header class="settings-card-head">
              <h3>{at("settings_payment_words")}</h3>
              <BuilderSegmented
                label={at("settings_payment_words_language")}
                labelHidden
                value={wordsLanguage}
                items={[
                  { value: "ru", label: at("settings_language_ru") },
                  { value: "en", label: at("settings_language_en") },
                ]}
                onchange={(value) => (wordsLanguage = value)}
              />
            </header>
            {#each words as [field, name] (field.key)}
              <SettingRow {field} label={name} hint="" />
            {/each}
          </section>
        {/if}
        {#if button.fields.length}
          <SettingsCard
            id={`button-${button.id}`}
            title={at("settings_payment_button_more")}
            fields={button.fields}
          />
        {/if}
      {/if}
    </div>
  {/snippet}
  {#snippet preview()}
    <SettingsPreview
      screen="payments"
      payments={paymentsFor(button ? wordsLanguage : page.language)}
      selected={button?.id.toLowerCase()}
      bind:device={size.device}
      large={size.beside ? { on: size.large, toggle: size.toggle } : undefined}
    />
  {/snippet}
</BuilderShell>

<style>
  .payment-webhook {
    display: grid;
    gap: 10px;
    padding: 0 18px 16px;
  }
  .payment-webhook p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
