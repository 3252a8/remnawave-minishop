<script lang="ts">
  import type { Snippet } from "svelte";
  import { Tabs } from "$components/ui/primitives.js";
  import { API_TOKENS_SETTINGS_SUBSECTION } from "$lib/admin/apiTokenApi";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import {
    SETTINGS_SCREEN_TABS,
    settingsBlocks,
    type PlacedSetting,
    type SettingsScreenId,
  } from "$lib/admin/settingsLayout";
  import type { PaymentProvider } from "$lib/admin/settingsPayments";
  import { providerBroken } from "$lib/admin/settingsProblems";
  import type { TranslationLanguage } from "$lib/admin/stores/translationsStore";
  import AdminJournal from "./AdminJournal.svelte";
  import ApiTokenManagement from "./ApiTokenManagement.svelte";
  import BalanceSettingsLink from "./BalanceSettingsLink.svelte";
  import CheckoutAppearanceLink from "./CheckoutAppearanceLink.svelte";
  import LoginMethods from "./LoginMethods.svelte";
  import LoginRewards from "./LoginRewards.svelte";
  import MenuButtonsField from "./MenuButtonsField.svelte";
  import NotificationDeliveryMatrix from "./NotificationDeliveryMatrix.svelte";
  import PaymentLibrary from "./PaymentLibrary.svelte";
  import RoleManagement from "./RoleManagement.svelte";
  import SettingRow from "./SettingRow.svelte";
  import SettingsCard from "./SettingsCard.svelte";
  import TelegramMenuAppearance from "./TelegramMenuAppearance.svelte";
  import PartnerProgramSettings from "./marketing/PartnerProgramSettings.svelte";
  import ReferralProgramSettings from "./marketing/ReferralProgramSettings.svelte";
  import type { createTelegramMenuSettingsAdapter } from "./telegramMenuSettings";
  import { settingsFieldAnchorKey } from "$lib/admin/settingsSections";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What one screen of the settings holds. Most are cards of rows; a screen with a table or an
  // editor of its own puts it here, and the settings it does not take stay rows.
  let {
    screen,
    tab,
    placed,
    providers,
    alerts,
    languages,
    telegramMenu,
    ontab,
    onprovider,
    onmenupreview,
    onNavigateSection,
  }: {
    screen: SettingsScreenId;
    tab?: string;
    placed: readonly PlacedSetting[];
    providers: readonly PaymentProvider[];
    alerts: readonly HealthAlert[];
    languages: TranslationLanguage[];
    telegramMenu: ReturnType<typeof createTelegramMenuSettingsAdapter>;
    ontab: (tab: string) => void;
    onprovider: (id: string) => void;
    onmenupreview: (parts: { tools: Snippet; view: Snippet } | null) => void;
    onNavigateSection: (section: string) => void;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const tabs = $derived(SETTINGS_SCREEN_TABS[screen]);
  const current = $derived(tab && tabs?.includes(tab) ? tab : tabs?.[0]);
  const blocks = $derived(settingsBlocks(placed, screen, current));
  const all = (group: string) => {
    const block = blocks.find((item) => item.group === group);
    return block ? [...block.fields, ...block.rare] : [];
  };
  const title = (group: string) => at(`settings_block_${group.replace(/-/g, "_")}`);
</script>

{#snippet cards(skip: readonly string[] = [])}
  {#each blocks.filter((block) => !skip.includes(block.group)) as block (block.group)}
    <SettingsCard
      id={block.group}
      title={blocks.length > 1 || block.rare.length ? title(block.group) : ""}
      fields={block.fields}
      rare={block.rare}
    />
  {/each}
{/snippet}

{#snippet body()}
  {#if screen === "payments" && current === "providers"}
    <PaymentLibrary
      {providers}
      broken={(provider) => providerBroken(provider, alerts)}
      onopen={onprovider}
    />
  {:else if screen === "payments"}
    {#if current === "balance"}
      <BalanceSettingsLink {at} onOpenSettingsPath={page.openPath} />
    {:else if current === "common"}
      <CheckoutAppearanceLink {at} {onNavigateSection} />
    {/if}
    {@render cards()}
  {:else if screen === "login-methods" && current === "methods"}
    <LoginMethods {placed} />
  {:else if screen === "login-methods" && current === "rewards"}
    <LoginRewards fields={all("rewards")} />
  {:else if screen === "notifications" && current === "channels"}
    {const fields = $derived(all("channels"))}
    {const preferences = $derived(
      fields.find((field) => field.key === "USER_NOTIFICATION_PREFERENCES_ENABLED")
    )}
    <section class="settings-card" data-settings-block="channels">
      <NotificationDeliveryMatrix
        {at}
        {fields}
        settingsDirty={tools.store.settingsDirty}
        valueFor={tools.value}
        onValueChange={(key, value) => tools.store.markDirty(key, value)}
        resetField={tools.reset}
        isOverridden={tools.overridden}
      />
      {#if preferences}<SettingRow field={preferences} />{/if}
    </section>
  {:else if screen === "programs"}
    <div class="settings-program" data-settings-program={current}>
      {#if current === "partner"}
        <PartnerProgramSettings {at} {onNavigateSection} onOpenSettingsPath={page.openPath} />
      {:else}
        <ReferralProgramSettings {at} highlightedSettingKey={page.highlighted} />
      {/if}
    </div>
  {:else if screen === "journal"}
    {const block = $derived(blocks[0])}
    {#if block}<AdminJournal fields={block.fields} rare={block.rare} />{/if}
  {:else if screen === "menu-buttons"}
    {const buttons = $derived(tools.field("MENU_BUTTONS_JSON"))}
    {#if tools.field("TELEGRAM_MENU_APPEARANCE_JSON")}
      <section
        class="settings-card is-padded"
        data-settings-anchor={settingsFieldAnchorKey("TELEGRAM_MENU_APPEARANCE_JSON")}
        tabindex="-1"
      >
        <TelegramMenuAppearance
          {at}
          api={telegramMenu.api}
          onOpenCustomButtons={telegramMenu.openCustomButtons}
          onSaved={telegramMenu.saveAppearance}
          subscribeSettingsSaved={telegramMenu.subscribeSettingsSaved}
          registerSaver={telegramMenu.registerSaver}
          reportDirty={telegramMenu.reportDirty}
          onpreview={onmenupreview}
        />
      </section>
    {/if}
    {#if buttons}
      <section
        class="settings-card is-padded"
        data-settings-anchor={settingsFieldAnchorKey(buttons.key)}
        tabindex="-1"
      >
        <header class="settings-block-head">
          <h3>{tools.label(buttons)}</h3>
          <p>{tools.description(buttons)}</p>
        </header>
        <MenuButtonsField
          {at}
          value={tools.textValue(buttons)}
          {languages}
          onValueChange={(value) => tools.set(buttons, value)}
        />
      </section>
    {/if}
  {:else if screen === "access"}
    <section class="settings-card" data-settings-block="administrators" tabindex="-1">
      <header class="settings-card-head">
        <h3>{at("roles_title", {}, "Administrators")}</h3>
      </header>
      <RoleManagement {at} />
    </section>
    <section
      class="settings-card"
      data-settings-block={API_TOKENS_SETTINGS_SUBSECTION}
      tabindex="-1"
    >
      <header class="settings-card-head">
        <h3>{at("api_tokens_title", {}, "API tokens and agents")}</h3>
      </header>
      <ApiTokenManagement {at} />
    </section>
  {:else}{@render cards()}{/if}
{/snippet}

{#if tabs}
  <Tabs.Root value={current} onValueChange={ontab}>
    <Tabs.List
      class="settings-tabs"
      aria-label={at(`settings_screen_${screen.replace(/-/g, "_")}`)}
    >
      {#each tabs as id (id)}
        <Tabs.Trigger class="settings-tab" value={id} data-settings-tab={id}
          >{at(`settings_tab_${id}`)}</Tabs.Trigger
        >
      {/each}
    </Tabs.List>
    <Tabs.Content class="settings-tab-body" value={current ?? ""}>{@render body()}</Tabs.Content>
  </Tabs.Root>
{:else}{@render body()}{/if}
