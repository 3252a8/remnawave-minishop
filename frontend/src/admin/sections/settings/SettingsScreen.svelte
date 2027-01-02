<script lang="ts">
  import type { Snippet } from "svelte";
  import { Tabs } from "$components/ui/primitives.js";
  import { API_TOKENS_SETTINGS_SUBSECTION } from "$lib/admin/apiTokenApi";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { isLoginWide, loginMethods } from "$lib/admin/settingsLogin";
  import { settingsBlocks, type PlacedSetting } from "$lib/admin/settingsLayout";
  import {
    SETTINGS_SCREEN_TABS,
    settingsScreenKey,
    type SettingsScreenId,
  } from "$lib/admin/settingsScreens";
  import type { PaymentProvider } from "$lib/admin/settingsPayments";
  import { providerBroken } from "$lib/admin/settingsProblems";
  import type { TranslationLanguage } from "$lib/admin/stores/translationsStore";
  import { getAdminComposition } from "../compositionContext";
  import AdminSectionTabs from "../../AdminSectionTabs.svelte";
  import BackupsSection from "../BackupsSection.svelte";
  import AdminJournal from "./AdminJournal.svelte";
  import ApiTokenManagement from "./ApiTokenManagement.svelte";
  import BalanceSettingsLink from "./BalanceSettingsLink.svelte";
  import CheckoutAppearanceLink from "./CheckoutAppearanceLink.svelte";
  import LoginMethods from "./LoginMethods.svelte";
  import LoginRewards from "./LoginRewards.svelte";
  import LoginWideChoice from "./LoginWideChoice.svelte";
  import MenuButtonsField from "./MenuButtonsField.svelte";
  import NotificationDeliveryMatrix, { DELIVERY_KEYS } from "./NotificationDeliveryMatrix.svelte";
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
    kept,
    visited,
    placed,
    providers,
    alerts,
    languages,
    telegramMenu,
    fmtDate,
    ontab,
    onprovider,
    onmenupreview,
    onNavigateSection,
  }: {
    screen: SettingsScreenId;
    tab?: string;
    /** Tabs that stay mounted once opened: their editors hold a draft. */
    kept: readonly string[];
    /** The tabs opened so far, as `screen/tab`. */
    visited: readonly string[];
    placed: readonly PlacedSetting[];
    providers: readonly PaymentProvider[];
    alerts: readonly HealthAlert[];
    languages: TranslationLanguage[];
    telegramMenu: ReturnType<typeof createTelegramMenuSettingsAdapter>;
    fmtDate: (value: unknown) => string;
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
  const mounted = $derived(kept.filter((id) => visited.includes(`${screen}/${id}`)));
  const composition = getAdminComposition();
  type Block = ReturnType<typeof settingsBlocks>[number];
  /** The look of the sign-in buttons: one row of its card. */
  const COMPACT = "WEBAPP_COMPACT_LOGIN_ENABLED";
  const title = (group: string) => at(`settings_block_${group.replace(/-/g, "_")}`);
  /** About how high the cards stand, in pixels: a row grows with its explanation. */
  const heightOf = (blocks: readonly Block[]) =>
    blocks.reduce(
      (sum, block) =>
        sum +
        (block.rare.length ? 114 : 66) +
        block.fields.reduce(
          (rows, field) => rows + 44 + Math.ceil(tools.description(field).length / 44) * 17,
          0
        ),
      0
    );
  /** A wide page sets the cards in two columns of about one height, in the order they have. */
  function columns(blocks: readonly Block[]): Block[][] {
    let best = blocks.length;
    let least = Infinity;
    for (let cut = 1; cut < blocks.length; cut += 1) {
      const uneven = Math.abs(heightOf(blocks.slice(0, cut)) - heightOf(blocks.slice(cut)));
      if (uneven < least) [least, best] = [uneven, cut];
    }
    return [blocks.slice(0, best), blocks.slice(best)].filter((column) => column.length);
  }
</script>

{#snippet card(block: Block, titled: boolean)}
  <SettingsCard
    id={block.group}
    title={titled ? title(block.group) : ""}
    fields={block.fields}
    rare={block.rare}
  />
{/snippet}

{#snippet cards(blocks: readonly Block[], titled = blocks.length > 1)}
  <div class="settings-columns">
    {#each columns(blocks) as column, index (index)}
      <div class="settings-column">
        {#each column as block (block.group)}
          {@render card(block, titled || block.rare.length > 0)}
        {/each}
      </div>
    {/each}
  </div>
{/snippet}

{#snippet body(opened: string | undefined)}
  {const blocks = $derived(settingsBlocks(placed, screen, opened))}
  {const find = (group: string) => blocks.find((block) => block.group === group)}
  {const rest = (...taken: string[]) => blocks.filter((block) => !taken.includes(block.group))}
  {#if screen === "payments" && opened === "providers"}
    <PaymentLibrary
      {providers}
      broken={(provider) => providerBroken(provider, alerts)}
      onopen={onprovider}
    />
  {:else if screen === "payments" && opened === "balance"}
    <div class="settings-columns">
      <div class="settings-column">
        {#each rest("checkout") as block (block.group)}{@render card(block, true)}{/each}
      </div>
      <div class="settings-column">
        {#each blocks.filter(({ group }) => group === "checkout") as block (block.group)}
          {@render card(block, true)}
        {/each}
        <CheckoutAppearanceLink {at} {onNavigateSection} />
        <BalanceSettingsLink {at} onOpenSettingsPath={page.openPath} />
      </div>
    </div>
  {:else if screen === "login-methods"}
    {const entry = $derived(find("registration"))}
    {const rewards = $derived(find("rewards"))}
    <LoginMethods {placed} />
    {#if entry}
      {const compact = $derived(entry.fields.find(({ key }) => key === COMPACT))}
      <SettingsCard
        id={entry.group}
        title={title(entry.group)}
        fields={entry.fields.filter(({ key }) => key !== COMPACT && !isLoginWide(key))}
        rare={entry.rare}
      >
        {#if compact}<SettingRow field={compact} />{/if}
        <LoginWideChoice methods={loginMethods(placed)} />
      </SettingsCard>
    {/if}
    {#if rewards}<LoginRewards fields={[...rewards.fields, ...rewards.rare]} />{/if}
  {:else if screen === "notifications" && opened === "clients"}
    {const channels = $derived(find("channels"))}
    {const rows = $derived(channels?.fields.filter(({ key }) => !DELIVERY_KEYS.has(key)) ?? [])}
    <div class="settings-columns">
      <div class="settings-column">
        {#if channels}
          <section class="settings-card" data-settings-block="channels">
            <header class="settings-card-head"><h3>{title("channels")}</h3></header>
            <p class="settings-card-note">{at("notification_delivery_hint")}</p>
            <NotificationDeliveryMatrix fields={channels.fields} />
            {#each rows as field (field.key)}<SettingRow {field} />{/each}
          </section>
        {/if}
      </div>
      <div class="settings-column">
        {#each rest("channels") as block (block.group)}{@render card(block, true)}{/each}
      </div>
    </div>
  {:else if screen === "notifications"}
    {const journal = $derived(find("journal"))}
    <div class="settings-columns">
      <div class="settings-column">
        {#if journal}<AdminJournal fields={journal.fields} rare={journal.rare} />{/if}
      </div>
      <div class="settings-column">
        {#each rest("journal") as block (block.group)}{@render card(block, true)}{/each}
      </div>
    </div>
  {:else if screen === "programs"}
    <div
      class="settings-program"
      data-settings-program={opened}
      data-keys={page.showKeys || undefined}
    >
      {#if opened === "partner"}
        <PartnerProgramSettings {at} {onNavigateSection} onOpenSettingsPath={page.openPath} />
      {:else}
        <ReferralProgramSettings {at} highlightedSettingKey={page.highlighted} />
      {/if}
    </div>
  {:else if screen === "menu" && opened === "buttons"}
    {const buttons = $derived(tools.field("MENU_BUTTONS_JSON"))}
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
    {#if tools.field("TELEGRAM_MENU_APPEARANCE_JSON")}
      <TelegramMenuAppearance
        {at}
        api={telegramMenu.api}
        onSaved={telegramMenu.saveAppearance}
        subscribeSettingsSaved={telegramMenu.subscribeSettingsSaved}
        subscribeOwnButtonsSaved={telegramMenu.subscribeOwnButtonsSaved}
        registerSaver={telegramMenu.registerSaver}
        reportDirty={telegramMenu.reportDirty}
        ownButtons={buttons && tools.dirty(buttons.key) ? tools.textValue(buttons) : undefined}
        onpreview={onmenupreview}
      />
    {/if}
  {:else if screen === "access" && opened === "access"}
    <RoleManagement {at} />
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
  {:else if screen === "data" && opened === "archives"}
    <!-- The former section: what plugins add to it stays with it. -->
    {#if composition}
      <AdminSectionTabs
        sectionId="backups"
        currentLang={page.language}
        {at}
        availableFeatures={composition.availableFeatures}
        featuresResolved={composition.featuresResolved}
        routePrefix={composition.routePrefix}
        {onNavigateSection}
        onOpenUserCard={composition.onOpenUserCard}
      >
        {#snippet section()}<BackupsSection {at} {fmtDate} />{/snippet}
      </AdminSectionTabs>
    {/if}
  {:else}{@render cards(blocks)}{/if}
{/snippet}

{#if tabs}
  <Tabs.Root value={current} onValueChange={ontab}>
    <Tabs.List class="settings-tabs" aria-label={at(settingsScreenKey(screen))}>
      {#each tabs as id (id)}
        <Tabs.Trigger class="settings-tab" value={id} data-settings-tab={id}
          >{at(`settings_tab_${id}`)}</Tabs.Trigger
        >
      {/each}
    </Tabs.List>
    <Tabs.Content class="settings-tab-body" value={current ?? ""}>
      {#each mounted as id (id)}
        <div hidden={id !== current}>{@render body(id)}</div>
      {/each}
      {#if current && !kept.includes(current)}{#key current}{@render body(current)}{/key}{/if}
    </Tabs.Content>
  </Tabs.Root>
{:else}{@render body(undefined)}{/if}
