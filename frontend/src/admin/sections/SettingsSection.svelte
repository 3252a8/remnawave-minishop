<script lang="ts">
  import { onDestroy, onMount, tick, untrack, type Snippet } from "svelte";
  import { prefersReducedMotion } from "svelte/motion";
  import { MediaQuery } from "svelte/reactivity";
  import {
    getAdminApi,
    getHealthStore,
    getSettingsStore,
    getTranslationsStore,
  } from "$lib/admin/context";
  import {
    API_TOKENS_SETTINGS_SUBSECTION,
    apiTokensSettingsSearchEntry,
  } from "$lib/admin/apiTokenApi";
  import { createSettingsFieldTools } from "$lib/admin/settingsFieldTools.svelte";
  import {
    paymentProviderGroups,
    placeSettings,
    resolveSettingsTarget,
    settingsTargetRoute,
    type SettingsTarget,
  } from "$lib/admin/settingsLayout";
  import {
    SETTINGS_SCREEN_TABS,
    settingsScreenKey,
    type SettingsScreenId,
  } from "$lib/admin/settingsScreens";
  import { publishSettingPlaces } from "$lib/admin/settingPlaces.svelte";
  import {
    buttonAudience,
    describePaymentProvider,
    paymentButtonPlace,
    providerEnabled,
    providerStepOf,
  } from "$lib/admin/settingsPayments";
  import { isLoginWide, LOGIN_WIDE_FOLD, loginMethods } from "$lib/admin/settingsLogin";
  import { paymentMethodOrderItems } from "$lib/admin/paymentMethodsOrder";
  import { concernsSettings, providerBroken } from "$lib/admin/settingsProblems";
  import {
    buildSettingsSearchEntries,
    normalizeSettingsSearchText,
    type SettingsSearchEntry,
  } from "$lib/admin/settingsSearch";
  import {
    SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS,
    normalizeSettingsPath,
    settingsEditorSections,
    settingsFieldAnchorKey,
    settingsPathKey,
    type AdminSettingField,
    type AdminSettingsSection,
    type SettingsPath,
  } from "$lib/admin/settingsSections";
  import { registerHeaderChanges } from "$lib/admin/sectionActions.svelte";
  import { screenState } from "$lib/admin/settingsStates";
  import { settingsTips } from "$lib/admin/settingsTips";
  import { filterServerStatusSettings } from "$lib/admin/serverStatusSettings";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";
  import { createPreviewSize } from "$lib/builder/previewSize.svelte";
  import { searchWithoutExtensionTab } from "$lib/extensions/composition";
  import { withRoutePrefix } from "$lib/webapp/routes.js";
  import type { Translate } from "$lib/webapp/types";
  import { Dialog } from "$components/ui/index.js";
  import { Eye, Code } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { SettingsMenuGroup, SettingsMenuItem } from "../settingsMenu";
  import PaymentEditor from "./settings/PaymentEditor.svelte";
  import SettingsChanges from "./settings/SettingsChanges.svelte";
  import SettingsIconPicker from "./settings/SettingsIconPicker.svelte";
  import SettingsHome from "./settings/SettingsHome.svelte";
  import SettingsList from "./settings/SettingsList.svelte";
  import SettingsLoadStatus from "./settings/SettingsLoadStatus.svelte";
  import SettingsPreview from "./settings/SettingsPreview.svelte";
  import SettingsProblems from "./settings/SettingsProblems.svelte";
  import SettingsScreen from "./settings/SettingsScreen.svelte";
  import SettingsScreenProblems from "./settings/SettingsScreenProblems.svelte";
  import SettingsSearch from "./settings/SettingsSearch.svelte";
  import { shownPayments, stepName } from "./settings/paymentWords";
  import { createSettingsPage, provideSettingsPage } from "./settings/settingsPage.svelte";
  import { createTelegramMenuSettingsAdapter } from "./settings/telegramMenuSettings";
  import { installBuilderStyles } from "../builder/builderStyles";
  import "./settings/settings.css";

  // The settings by what the owner sets up: the overview with what is worth doing and every
  // screen, then one screen and, where the settings change what the customer sees, its preview
  // beside it. The menu of the screens is the panel's sidebar. A payment system opens in the
  // editors' shell.
  // Changes of every screen are saved together, by the page's one Save.
  let {
    at,
    t,
    fmtDate,
    onSettingsSaved,
    currentLang = "ru",
    settingsMenu = [],
    settingsPath = [],
    routePrefix = "",
    appRepositoryUrl = "https://minishop.minidoc.cc/",
    onSettingsPathChange = () => {},
    onNavigateSection = () => {},
  }: {
    at: Translate;
    /** The words of the customer's app: the preview speaks them. */
    t: Translate;
    fmtDate: (value: unknown) => string;
    onSettingsSaved: (payload: SettingsSavedPayload) => void | Promise<void>;
    currentLang?: string;
    settingsMenu?: SettingsMenuGroup[];
    settingsPath?: SettingsPath;
    routePrefix?: string;
    appRepositoryUrl?: string;
    onSettingsPathChange?: (path: SettingsPath) => void;
    onNavigateSection?: (section: string) => void;
  } = $props();

  installBuilderStyles();

  const KEYS_SHOWN = "minishop_admin_settings_keys";
  /** What the customer sees changes with these settings; the preview keeps its place on each tab. */
  const PREVIEWED = new Set<SettingsScreenId>(["payments", "login-methods", "menu"]);
  /** The archives are a page of their own: they open even when the settings failed to load. */
  const WITHOUT_SETTINGS: SettingsScreenId = "data";
  /** Their editors save through contracts of their own: the draft lives while they are mounted. */
  const KEPT: Partial<Record<SettingsScreenId, readonly string[]>> = {
    programs: ["referral", "partner"],
    menu: ["buttons"],
  };

  const store = getSettingsStore();
  const translations = getTranslationsStore();
  const health = getHealthStore();
  const telegramMenu = createTelegramMenuSettingsAdapter(store, getAdminApi());
  const tools = createSettingsFieldTools({ store, at: () => at, language: () => currentLang });

  let target = $state<SettingsTarget | null>(null);
  let highlighted = $state("");
  /** A setting of another provider of statuses shows once the search leads to it. */
  let revealedKey = $state("");
  let showKeys = $state(readKeysShown());
  /** Right after the press: what has appeared, for on a phone the settings are a screen away. */
  let keysExplained = $state(false);
  /** The kept screens and tabs opened so far: `menu`, `menu/buttons`. */
  let visited = $state<string[]>([]);
  let menuPreview = $state<{ tools: Snippet; view: Snippet } | null>(null);
  let previewOpen = $state(false);
  let appliedPath = "";
  /** On a phone the way back from a screen leads to the same place of the overview. */
  const phone = new MediaQuery("max-width: 1023px");
  let overviewTop = 0;
  let highlightTimer: ReturnType<typeof setTimeout> | undefined;

  const sections = $derived(
    settingsEditorSections((store.settingsSections || []) as AdminSettingsSection[])
  );
  const failed = $derived(!sections.length && Boolean(store.settingsLoadError));
  const shown = $derived(
    filterServerStatusSettings(sections, store.settingsDirty, revealedKey)
      .filter((section) => !SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS.has(section.id))
      .map((section) => ({
        ...section,
        fields: section.fields.filter(
          (field) => field.key !== "PRIVACY_POLICY_URL" && field.key !== "USER_AGREEMENT_URL"
        ),
      }))
      .filter((section) => section.fields.length > 0)
  );
  const placed = $derived(placeSettings(shown));
  const providers = $derived(paymentProviderGroups(shown).map(describePaymentProvider));
  const alerts = $derived(health.alerts.filter(concernsSettings));
  const screen = $derived<SettingsScreenId>(target?.screen ?? "general");
  const tab = $derived(target?.tab ?? SETTINGS_SCREEN_TABS[screen]?.[0]);
  const provider = $derived(providers.find((item) => item.id === target?.provider));
  const methods = $derived(
    loginMethods(placed)
      .filter((method) => tools.value(method.toggle))
      .map((method) => method.id)
  );
  const order = $derived(tools.field("PAYMENT_METHODS_ORDER"));
  const paymentsFor = (language: string) =>
    shownPayments(
      tools,
      paymentMethodOrderItems(order && tools.value(order), order?.payment_method_options ?? []),
      providers,
      (item, button) =>
        buttonAudience(item, button, tools.value) === "all" && !providerBroken(item, alerts),
      language
    );
  // Beside the order the customer's screen speaks the language whose texts are edited there.
  const payments = $derived.by(() =>
    paymentsFor(screen === "payments" && tab === "order" ? page.wordsLanguage : currentLang)
  );
  /** The settings open with their overview; a screen takes its place. */
  const overview = $derived(!target);
  const previewed = $derived(PREVIEWED.has(screen) && !overview);
  const ownButtons = $derived(screen === "menu" && tab === "buttons");
  const menuWithoutSettings = $derived(
    settingsMenu
      .map((group) => ({
        ...group,
        items: group.items.filter((item) => item.section || item.screen === WITHOUT_SETTINGS),
      }))
      .filter((group) => group.items.length)
  );
  const tips = $derived(
    settingsTips({
      tools,
      logins: methods.length,
      payments: providers.filter((item) => providerEnabled(item, tools.value)).length,
      reported: new Set(alerts.map((alert) => alert.message_key)),
    })
  );
  const size = createPreviewSize(() => null, "min-width: 1280px");

  const screenName = (id: SettingsScreenId) => at(settingsScreenKey(id));
  function readKeysShown(): boolean {
    try {
      return window.localStorage.getItem(KEYS_SHOWN) === "1";
    } catch {
      return false;
    }
  }
  function toggleKeys(): void {
    showKeys = !showKeys;
    keysExplained = showKeys;
    try {
      window.localStorage.setItem(KEYS_SHOWN, showKeys ? "1" : "0");
    } catch {
      // Private windows may refuse the storage: the choice lasts until the page is left.
    }
  }

  /* ——— Search ——— */
  const placeOf = (key: string) => placed.find(({ field }) => field.key === key)?.place;
  const providerOf = (group: string) =>
    group.startsWith("provider-")
      ? providers.find((item) => `provider-${item.id}` === group)
      : undefined;
  function pathOf(key: string): string {
    const place = placeOf(key);
    if (!place) return "";
    if (isLoginWide(key)) return `${screenName(place.screen)} / ${at("settings_login_wide")}`;
    const owner = providerOf(place.group);
    if (owner) {
      const step = providerStepOf(owner, key);
      return [screenName("payments"), owner.id, step === "connection" ? "" : stepName(at, step)]
        .filter(Boolean)
        .join(" / ");
    }
    const method = place.group.startsWith("method-") ? place.group.slice("method-".length) : "";
    const inner = method
      ? at(`settings_subsection_${method}`, {}, method)
      : place.tab
        ? at(`settings_tab_${place.tab}`)
        : at(`settings_block_${place.group.replace(/-/g, "_")}`, {}, "");
    return [screenName(place.screen), inner].filter(Boolean).join(" / ");
  }

  function sectionTitle(id: string): string {
    if (id === "referral") return at("marketing_programs_referral", {}, "Referral program");
    if (id === "partner") return at("marketing_programs_partner", {}, "Partner program");
    return at(`settings_section_${id}`, {}, id);
  }
  const searchText = (...parts: string[]) =>
    normalizeSettingsSearchText(parts.filter(Boolean).join(" "));
  function programEntry(id: "referral" | "partner", extra: string): SettingsSearchEntry {
    const label = sectionTitle(id);
    const description = at(`marketing_programs_${id}_hint`);
    return {
      key: `${id.toUpperCase()}_PROGRAM_SETTINGS`,
      sectionId: id,
      subsectionId: null,
      label,
      description,
      pathLabel: `${screenName("programs")} / ${label}`,
      anchorKey: "",
      // Synonyms live in the locale files like every other searchable string,
      // so a Russian admin finds the section by a Russian word.
      searchText: searchText(label, description, at(`marketing_programs_${id}_keywords`), extra),
    };
  }
  const accessPath = $derived(`${screenName("access")} / ${at("settings_tab_access")}`);
  const entries = $derived<SettingsSearchEntry[]>([
    ...buildSettingsSearchEntries(sections, {
      sectionTitle,
      at,
      subsectionTitle: tools.subsectionTitle,
      fieldLabelText: tools.label,
      fieldDescriptionText: tools.description,
    }).map((entry) => {
      const field = tools.field(entry.key);
      const path = entry.navigationSection ? "" : pathOf(entry.key);
      // A setting is found by its former name and section too: guides and habits keep them.
      const former = field ? tools.manifestLabel(field) : "";
      return {
        ...entry,
        pathLabel: path || entry.pathLabel,
        searchText: searchText(entry.searchText, former, path),
      };
    }),
    programEntry("referral", "REFERRAL_PROGRAM_SETTINGS"),
    programEntry("partner", "PARTNER_PROGRAM_SETTINGS PARTNER_WITHDRAWAL_METHODS_JSON"),
    {
      key: "BIRTHDAY_ACTIVATION_CAMPAIGN",
      sectionId: "promos",
      subsectionId: "personal",
      label: at("promo_birthday_title"),
      description: at("promo_birthday_hint"),
      pathLabel: at("promo_birthday_search_path"),
      anchorKey: "birthday-activation-settings",
      navigationSection: "promos",
      searchText: searchText(
        at("promo_birthday_title"),
        at("promo_birthday_hint"),
        at("promo_birthday_search_keywords"),
        "BIRTHDAY_ACTIVATION_CODE_DAYS",
        "BIRTHDAY_ACTIVATION_CAMPAIGN"
      ),
    },
    {
      key: "ADMINISTRATORS",
      sectionId: "general",
      subsectionId: "administrators",
      label: at("roles_title", {}, "Administrators"),
      description: at("roles_hint"),
      pathLabel: accessPath,
      anchorKey: "",
      searchText: searchText(at("roles_title"), at("roles_hint"), "ADMINISTRATORS"),
    },
    { ...apiTokensSettingsSearchEntry(at), pathLabel: accessPath },
  ]);

  function choose(entry: SettingsSearchEntry): void {
    if (entry.navigationSection) {
      window.history.replaceState(window.history.state, "", `#${entry.anchorKey}`);
      onNavigateSection(entry.navigationSection);
    } else if (entry.sectionId === "referral" || entry.sectionId === "partner") {
      open({ screen: "programs", tab: entry.sectionId });
      if (tools.field(entry.key)) void show(entry.key);
    } else if (entry.key === "ADMINISTRATORS" || entry.key === "API_TOKENS") {
      const group = entry.key === "API_TOKENS" ? API_TOKENS_SETTINGS_SUBSECTION : "administrators";
      open({ screen: "access", tab: "access", group });
    } else {
      revealedKey = entry.key;
      jump(entry.key);
    }
  }

  /** Leads to a setting wherever it stands: opens its screen, its step and its fold. */
  function jump(key: string): void {
    const place = placeOf(key);
    if (!place) {
      const entry = entries.find((item) => item.key === key);
      if (entry && (entry.navigationSection || entry.sectionId !== "pricing")) choose(entry);
      return;
    }
    const owner = providerOf(place.group);
    if (owner) {
      page.open(place.group);
      open({
        screen: "payments",
        tab: "providers",
        provider: owner.id,
        step: providerStepOf(owner, key),
      });
    } else {
      const isMethod = place.group.startsWith("method-");
      page.open(place.group);
      if (isMethod && place.rare) page.open(`${place.group}-more`);
      open({ screen: place.screen, tab: place.tab });
    }
    void show(key);
  }

  async function show(key: string): Promise<void> {
    clearTimeout(highlightTimer);
    highlighted = key;
    if (isLoginWide(key)) page.open(LOGIN_WIDE_FOLD);
    highlightTimer = setTimeout(() => (highlighted = ""), 2600);
    await tick();
    // An editor opens and a program loads its rows a moment later: wait for the row itself.
    const anchor = `[data-settings-anchor="${CSS.escape(settingsFieldAnchorKey(key))}"]`;
    await reveal(anchor, true);
  }

  async function reveal(selector: string, focus = false): Promise<void> {
    for (let attempt = 0; attempt < 40 && alive; attempt += 1) {
      const scopes = [document.querySelector(".cb-editor-dialog"), document];
      const node = scopes
        .flatMap((scope) => [...(scope?.querySelectorAll<HTMLElement>(selector) ?? [])])
        .find((item) => item.getClientRects().length > 0);
      if (node) {
        const row = node.closest("tr") ?? node;
        row.scrollIntoView({
          block: row.clientHeight > window.innerHeight * 0.7 ? "start" : "center",
          behavior: prefersReducedMotion.current ? "auto" : "smooth",
        });
        if (focus) {
          if (!node.matches("[tabindex], button")) node.tabIndex = -1;
          node.focus({ preventScroll: true });
        }
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
  }

  /* ——— Addresses ——— */
  let alive = true;
  function open(next: SettingsTarget, replace = false): void {
    arrive(next);
    writeRoute(settingsTargetRoute(next), replace);
  }
  const scroller = () => document.querySelector(".admin-main");
  function arrive(next: SettingsTarget): void {
    if (!target) overviewTop = phone.current ? (scroller()?.scrollTop ?? 0) : 0;
    const moved = next.screen !== target?.screen || next.tab !== target?.tab;
    target = next;
    previewOpen = false;
    keysExplained = false;
    if (KEPT[next.screen]) {
      const open = `${next.screen}/${next.tab ?? SETTINGS_SCREEN_TABS[next.screen]?.[0]}`;
      const fresh = [next.screen, open].filter((id) => !visited.includes(id));
      if (fresh.length) visited = [...visited, ...fresh];
    }
    if (next.group) {
      if (next.group.startsWith("method-")) page.open(next.group);
      void tick().then(() => reveal(`[data-settings-block="${CSS.escape(next.group!)}"]`));
    } else if (moved && !next.provider) {
      scroller()?.scrollTo({ top: 0 });
    }
  }
  function writeRoute(segments: SettingsPath, replace = false): void {
    if (window.location.protocol === "file:") return;
    appliedPath = settingsPathKey(segments);
    const suffix = segments.length ? `/${segments.join("/")}` : "";
    const path = withRoutePrefix(`/admin/settings${suffix}`, routePrefix);
    if (window.location.pathname === path) return;
    // The tab of a plugin belongs to the screen it was opened on.
    const search = replace ? window.location.search : searchWithoutExtensionTab();
    window.history[replace ? "replaceState" : "pushState"](null, "", `${path}${search}`);
    onSettingsPathChange(segments);
  }
  /** The panel hands over at most what its route keeps; the address may know more. */
  function urlPath(): SettingsPath {
    const prefix = String(routePrefix || "").replace(/\/+$/, "");
    const { pathname } = window.location;
    const route =
      prefix && pathname.toLowerCase().startsWith(`${prefix.toLowerCase()}/`)
        ? pathname.slice(prefix.length)
        : pathname;
    const rest = /^\/admin\/settings\/(.+)$/i.exec(route)?.[1];
    if (!rest) return [];
    return normalizeSettingsPath(
      rest.split("/").map((segment) => {
        try {
          return decodeURIComponent(segment);
        } catch {
          return segment;
        }
      })
    );
  }
  $effect(() => {
    const asked = normalizeSettingsPath(settingsPath);
    const fromUrl = urlPath();
    const path = fromUrl.length > asked.length ? fromUrl : asked;
    if (!shown.length && !(failed && path[0] === WITHOUT_SETTINGS)) {
      target = null;
      return;
    }
    const key = settingsPathKey(path);
    if (key === appliedPath && (target || !key)) return;
    appliedPath = key;
    const next = resolveSettingsTarget(path, shown);
    if (next) arrive(next);
    else if (target) {
      target = null;
      void tick().then(() => scroller()?.scrollTo({ top: overviewTop }));
    }
  });

  const page = provideSettingsPage(
    createSettingsPage({
      tools,
      t: () => t,
      language: () => currentLang,
      showKeys: () => showKeys,
      highlighted: () => highlighted,
      languages: () => translations.translationLanguages || [],
      repositoryUrl: () => appRepositoryUrl,
      pathOf,
      paymentButton: (id) => paymentButtonPlace(providers, id),
      openPath: (path) => {
        const next = resolveSettingsTarget(path, shown);
        if (next) open(next);
      },
      openSection: (section) => onNavigateSection(section),
      jump,
    })
  );
  function openItem(item: SettingsMenuItem): void {
    if (item.screen) open({ screen: item.screen });
    else if (item.section) onNavigateSection(item.section.id);
  }
  // The address takes the place of a former one, and the header and the menu follow it.
  $effect(() => {
    const route = target && settingsTargetRoute(target);
    if (route) untrack(() => settingsPathKey(route) !== appliedPath && writeRoute(route, true));
  });
  $effect(() =>
    publishSettingPlaces(new Map(placed.map(({ field, place }) => [field.key, place.screen])))
  );
  const save = () => void store.saveSettings(onSettingsSaved);
  const iconValue = (field: AdminSettingField | null) =>
    field ? String(tools.value(field) || field.placeholder || "").trim() : "";

  $effect(() => registerHeaderChanges("settings", headerChanges));
  onMount(() => {
    void store.loadSettings();
    void translations.loadTranslations();
    return telegramMenu.subscribeDraftInvalidation();
  });
  onDestroy(() => {
    alive = false;
    clearTimeout(highlightTimer);
  });
</script>

{#snippet screenBody(id: SettingsScreenId)}
  <SettingsScreen
    screen={id}
    tab={id === screen ? tab : undefined}
    kept={KEPT[id] ?? []}
    {visited}
    {placed}
    {providers}
    {alerts}
    languages={translations.translationLanguages || []}
    {telegramMenu}
    {fmtDate}
    ontab={(next) => open({ screen: id, tab: next })}
    onprovider={(next) => open({ screen: "payments", tab: "providers", provider: next })}
    onmenupreview={(parts) => (menuPreview = parts)}
    {onNavigateSection}
  />
{/snippet}

{#snippet preview(large: { on: boolean; toggle: () => void } | undefined)}
  <SettingsPreview
    {screen}
    {payments}
    {ownButtons}
    bind:device={size.device}
    {large}
    telegram={ownButtons ? menuPreview?.view : undefined}
    telegramTools={ownButtons ? menuPreview?.tools : undefined}
  />
{/snippet}

{#snippet headerChanges()}
  <SettingsChanges {page} onjump={jump} />
{/snippet}

<SettingsLoadStatus {at} {currentLang} empty={!shown.length} />
{#if shown.length}
  <!-- On a phone a screen keeps the search; the rest of the bar is on the overview. -->
  <div class={["settings-bar", { "is-list": overview }]}>
    <SettingsSearch {at} {entries} current={highlighted} onchoose={choose} />
    {#if !overview}<SettingsProblems {alerts} />{/if}
    <AdminButton
      data-settings-keys
      aria-pressed={showKeys}
      title={at("settings_show_keys_hint")}
      onclick={toggleKeys}
      ><Code size={15} aria-hidden="true" />{at("settings_show_keys")}</AdminButton
    >
    {#if previewed && !size.beside && !provider}
      <AdminButton data-open-preview onclick={() => (previewOpen = true)}
        ><Eye size={16} aria-hidden="true" /><span>{at("settings_preview")}</span></AdminButton
      >
    {/if}
    {#if keysExplained}
      <p class="settings-keys-note" role="status">{at("settings_show_keys_note")}</p>
    {/if}
  </div>
  {#if overview}
    <SettingsHome {tips} {alerts} />
    <SettingsList
      menu={settingsMenu}
      stateOf={(id) => screenState(id, { tools, placed, providers })}
      {alerts}
      onopen={openItem}
    />
  {/if}
{:else if failed && overview}
  <SettingsList
    menu={menuWithoutSettings}
    stateOf={() => ({ line: "" })}
    {alerts}
    onopen={openItem}
  />
{/if}
{#if shown.length || target}
  <!-- The overview hides the kept screens, not drops them: their drafts live on. -->
  <div
    class={["settings-page", { "has-preview": previewed }]}
    data-settings-screen={overview ? undefined : screen}
    hidden={overview}
  >
    <div class="settings-main">
      <SettingsScreenProblems {screen} {alerts} />
      {#each Object.keys(KEPT).filter((id) => visited.includes(id)) as id (id)}
        <div hidden={id !== screen}>{@render screenBody(id as SettingsScreenId)}</div>
      {/each}
      {#if !KEPT[screen] && !overview}{#key screen}{@render screenBody(screen)}{/key}{/if}
    </div>
    {#if previewed && size.beside && !provider}
      <aside class="settings-aside" aria-label={at("settings_preview")}>
        {@render preview({ on: false, toggle: () => (previewOpen = true) })}
      </aside>
    {/if}
  </div>
{/if}

<Dialog
  open={previewOpen && previewed}
  portal
  mobileFullscreen
  title={at("settings_preview")}
  class="admin-dialog cb-preview-over"
  closeLabel={at("close")}
  onclose={() => (previewOpen = false)}
>
  {@render preview(size.beside ? { on: true, toggle: () => (previewOpen = false) } : undefined)}
</Dialog>

{#if provider}
  <PaymentEditor
    {provider}
    step={target?.step}
    broken={providerEnabled(provider, tools.value) && providerBroken(provider, alerts)}
    {paymentsFor}
    saving={store.settingsSaving}
    onstep={(step) => open({ ...target!, step: step === "connection" ? undefined : step }, true)}
    onleave={() => open({ screen: "payments", tab: "providers" })}
    onsave={save}
    onjump={jump}
  />
{/if}

<!-- Mounted when asked for: the window opened last stands over the payment system's editor. -->
{#if page.iconField}
  <SettingsIconPicker field={page.iconField} {iconValue} />
{/if}
