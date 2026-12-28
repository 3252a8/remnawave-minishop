<script lang="ts">
  import { localizedThemeName } from "$lib/webapp/themeStyle";
  import { onMount, tick } from "svelte";
  import {
    AdminButton,
    AdminEmptyState,
    AdminField,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { Dialog, FileInput, Input } from "$components/ui/index.js";
  import { FileText, Plus, Sliders, Trash2, Upload } from "$components/ui/icons.js";
  import {
    getAdminApi,
    getSettingsStore,
    getTariffsStore,
    getThemesStore,
  } from "$lib/admin/context";
  import { fmtDateShort } from "$lib/admin/format.js";
  import { tariffDisplayName, tariffGbLimit } from "$lib/admin/tariffDisplay";
  import type { CheckoutLayout, CheckoutScenario, LocalizedText } from "$lib/checkout/layout";
  import {
    CHECKOUT_NAME_LIMIT,
    findBlock,
    nameIn,
    oneName,
    layoutFileName,
    parseLayoutFile,
  } from "$lib/admin/checkoutLayoutEditor";
  import { copiedName } from "$lib/builder/draft";
  import { downloadJsonFile } from "$lib/builder/files";
  import { BASE_SCREEN } from "$lib/admin/checkoutScreens";
  import { blockView } from "$lib/admin/checkoutLayoutEditorBlocks";
  import {
    activateCheckoutLayout,
    checkoutLayoutErrorCode,
    checkoutLayoutErrorPath,
    copyCheckoutLayout,
    deleteCheckoutLayout,
    importCheckoutLayout,
    listCheckoutLayouts,
    type CheckoutLayoutItem,
  } from "$lib/admin/checkoutLayoutsApi";
  import type { Translate } from "$lib/webapp/types";
  import type { CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
  import BuilderLibraryToolbar from "../../../builder/BuilderLibraryToolbar.svelte";
  import CheckoutLayoutCard from "./CheckoutLayoutCard.svelte";
  import {
    changesClassicLayout,
    CHECKOUT_EDITOR_SETTING_KEYS,
    CLASSIC_KEYS,
    createCheckoutStoreSettings,
  } from "$lib/admin/checkoutStoreSettings.svelte";
  import { takeEditorRequest } from "$lib/builder/request";
  import {
    settingsSearchTargetKey,
    clearSettingsSearchTarget,
  } from "$lib/admin/settingsSearchTarget";
  import { lazyScreen } from "$lib/webapp/lazyScreen.svelte";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";
  import { blockViewLabel, checkoutLabels, layoutName, type TariffRow } from "./checkoutLabels";

  let {
    at,
    currentLang = "ru",
    onSettingsSaved = () => {},
  }: {
    at: Translate;
    currentLang?: string;
    onSettingsSaved?: (payload: SettingsSavedPayload) => void | Promise<void>;
  } = $props();

  // The editor and the live preview are far heavier than the library: they are
  // loaded when one of them is about to open.
  const parts = lazyScreen(() =>
    import("./checkoutEditorParts").then((module) => ({ default: module }))
  );
  const CheckoutLayoutEditor = $derived(parts.component?.CheckoutLayoutEditor);
  const CheckoutPreviewPane = $derived(parts.component?.CheckoutPreviewPane);
  $effect(() => {
    if (editing || previewing) parts.load();
  });
  $effect(() => {
    if (!parts.failed || !(editing || previewing)) return;
    editing = null;
    previewing = null;
    failure = at("checkout_layout_action_failed");
  });

  const api = getAdminApi();
  const tariffsStore = getTariffsStore();
  const settingsStore = getSettingsStore();
  const themesStore = getThemesStore();
  const store = createCheckoutStoreSettings(settingsStore, (payload) => onSettingsSaved(payload));
  // `at` keeps its identity when the admin language changes; the language is
  // the signal that the option names must be read again.
  const labels = $derived.by(() => {
    void currentLang;
    return checkoutLabels(at);
  });
  let items = $state<CheckoutLayoutItem[] | null>(null);
  let activeKey = $state<string | null>(null);
  let loadFailed = $state(false);
  let busy = $state(false);
  let status = $state("");
  let failure = $state("");
  let editing = $state<CheckoutLayoutItem | null>(null);
  let initialSetting = $state("");
  let previewing = $state<CheckoutLayoutItem | null>(null);
  let previewScenario = $state<CheckoutScenario>("first_purchase");
  let removing = $state<CheckoutLayoutItem | null>(null);
  // A built-in the shop already has a version of: open that one or start over?
  let asking = $state<{ item: CheckoutLayoutItem; own: CheckoutLayoutItem } | null>(null);
  let removeFailure = $state("");
  let tariffsFailed = $state(false);
  let creating = $state(false);
  let createBase = $state("showcase");
  let createName = $state("");
  let guideOpen = $state(false);
  let library = $state<HTMLElement | null>(null);
  let importInput = $state<HTMLInputElement | null>(null);

  const effectiveActive = $derived(activeKey || "classic");
  const createPlaceholder = $derived.by(() => {
    const base = (items || []).find((item) => item.key === createBase);
    return base ? nameIn(copyName(base), currentLang) : "";
  });
  // A broken template shows what could be read of it: nothing is made from that.
  const readable = $derived((items || []).filter((item) => item.state !== "broken"));
  const tariffRows = $derived<TariffRow[]>(
    (tariffsStore.tariffsCatalog.tariffs || [])
      // A hidden tariff with a private link is sold too; a plain hidden one is not.
      .filter((tariff) => tariff.enabled !== false || tariff.access_code)
      .map((tariff) => ({
        key: tariff.key,
        legacyKeys: tariff.legacy_keys || [],
        linkOnly: tariff.enabled === false,
        name:
          (currentLang === "en" ? tariff.names?.en : tariff.names?.ru) || tariffDisplayName(tariff),
        meta: at("checkout_layout_tariff_meta", {
          traffic: tariffGbLimit(tariff.monthly_gb, at("checkout_layout_unlimited")),
          devices: tariff.hwid_device_limit ?? "—",
        }),
      }))
  );

  // The shop's catalog for the preview: what the owner sells, as it is
  // already in the admin store (no request of the preview's own).
  const previewTariffs = $derived<CheckoutPreviewTariffs>({
    tariffs: tariffsStore.tariffsCatalog.tariffs || [],
    currency: tariffsStore.tariffsCatalog.default_currency || "rub",
    defaultTariff: tariffsStore.tariffsCatalog.default_tariff,
  });

  async function load() {
    loadFailed = false;
    try {
      const result = await listCheckoutLayouts(api);
      items = result.layouts;
      activeKey = result.active_key;
    } catch {
      loadFailed = true;
    }
  }
  // A field search targets the template that owns the setting. The link from
  // Payments and the shared subscription description open the active template.
  function openRequested() {
    if (!library || loadFailed) return;
    const key = settingsSearchTargetKey();
    const requested = takeEditorRequest("checkout");
    const setting = CHECKOUT_EDITOR_SETTING_KEYS.includes(key) ? key : "";
    if (!requested && !setting) return;
    const target = CLASSIC_KEYS.includes(setting) ? "classic" : effectiveActive;
    const item = readable.find((entry) => entry.key === target);
    library.scrollIntoView({ block: "start" });
    if (!item) return;
    if (setting) clearSettingsSearchTarget(setting);
    edit(item, setting);
  }
  onMount(() => {
    void load().then(openRequested);
    // Classic's own settings are part of its template on the server.
    return settingsStore.registerSavedListener((payload) => {
      if (changesClassicLayout(payload)) void load();
    });
  });

  function title(item: CheckoutLayoutItem): string {
    return layoutName(labels, item.key, item.name, currentLang);
  }
  function description(item: CheckoutLayoutItem): string {
    if (labels.builtins[item.key]) return labels.builtins[item.key].description;
    const layout = item.layout;
    const tariffs = findBlock(layout, "tariffs");
    const parts = [
      labels.windows[layout.window.phone],
      tariffs
        ? blockViewLabel(labels, "tariffs", blockView(tariffs, BASE_SCREEN), BASE_SCREEN)
        : "",
      labels.flows[layout.flow],
    ].filter(Boolean);
    const base = item.based_on ? (labels.builtins[item.based_on]?.name ?? item.based_on) : "";
    return base
      ? at("checkout_layout_desc_copy", { base, details: parts.join(" · ") })
      : parts.join(" · ");
  }
  function source(item: CheckoutLayoutItem): string {
    // A theme brought it: `theme:<key>/<file>`, of a long key its first 33 characters.
    const brought = item.origin?.startsWith("theme:") ? item.origin.slice(6).split("/")[0] : "";
    if (brought) {
      const theme = themesStore.savedThemesCatalog.themes.find(
        (entry) => entry.key.slice(0, 33) === brought
      );
      return at("checkout_layout_source_theme", {
        theme: (theme && localizedThemeName(theme, currentLang)) || brought,
      });
    }
    if (item.builtin)
      return item.key === "classic"
        ? at("checkout_layout_source_default")
        : at("checkout_layout_source_builtin");
    return item.updated_at
      ? at("checkout_layout_source_own_date", { date: fmtDateShort(item.updated_at) })
      : at("checkout_layout_source_own");
  }
  function report(cause: unknown) {
    const code = checkoutLayoutErrorCode(cause);
    const path = checkoutLayoutErrorPath(cause);
    failure =
      code === "checkout_layout_invalid"
        ? at("checkout_layout_invalid", { field: path || "—" })
        : at("checkout_layout_action_failed");
  }
  async function run(action: () => Promise<void>) {
    if (busy) return;
    busy = true;
    status = "";
    failure = "";
    try {
      await action();
    } catch (cause) {
      report(cause);
    } finally {
      busy = false;
    }
  }
  async function loadTariffs() {
    const before = tariffsStore.tariffsCatalog;
    tariffsFailed = false;
    try {
      await tariffsStore.loadTariffs();
      // A refusal is a toast of the store: the catalog stays the one it was.
      tariffsFailed = tariffsStore.tariffsCatalog === before;
    } catch {
      tariffsFailed = true;
    }
  }
  function ensureTariffs() {
    if (!tariffsStore.tariffsCatalog.tariffs?.length && !tariffsStore.tariffsLoading)
      void loadTariffs();
  }
  /** A closed dialog may have lost the button it was opened with: the menu of a card is gone. */
  async function focusLibrary(key = "") {
    await tick();
    const card = key && library?.querySelector(`[data-layout-key="${CSS.escape(key)}"]`);
    const target =
      (card && card.querySelector<HTMLElement>(".cb-card-tools button:not(:disabled)")) ||
      library?.querySelector<HTMLElement>("[data-library-create]");
    target?.focus({ preventScroll: true });
  }
  function edit(item: CheckoutLayoutItem, setting = "") {
    initialSetting = setting;
    ensureTariffs();
    editing = item;
  }
  /** The latest own template made from a built-in, the one its owner most likely means. */
  function ownVersion(item: CheckoutLayoutItem): CheckoutLayoutItem | null {
    const own = readable.filter((entry) => !entry.builtin && entry.based_on === item.key);
    own.sort((left, right) => (right.updated_at || "").localeCompare(left.updated_at || ""));
    return own[0] ?? null;
  }
  /** Any template opens to be changed: what is saved of a built-in becomes a template of its own. */
  function tune(item: CheckoutLayoutItem) {
    const own = item.builtin ? ownVersion(item) : null;
    if (own) asking = { item, own };
    else edit(item);
  }
  function answer(target: CheckoutLayoutItem) {
    asking = null;
    edit(target);
  }
  function upsert(item: CheckoutLayoutItem) {
    const list = items || [];
    items = list.some((entry) => entry.key === item.key)
      ? list.map((entry) => (entry.key === item.key ? item : entry))
      : [...list, item];
  }
  function copyName(item: CheckoutLayoutItem): LocalizedText {
    const name = copiedName(
      title(item),
      (base) => at("checkout_layout_copy_name", { name: base }),
      CHECKOUT_NAME_LIMIT
    );
    return oneName(name, currentLang);
  }
  function copy(item: CheckoutLayoutItem, name: LocalizedText = copyName(item)) {
    void run(async () => {
      const created = await copyCheckoutLayout(api, item.key, name);
      upsert(created);
      status = at("checkout_layout_copied", { name: title(created) });
      creating = false;
      edit(created);
    });
  }
  function activate(item: CheckoutLayoutItem) {
    void run(async () => {
      activeKey = await activateCheckoutLayout(api, item.key === "classic" ? null : item.key);
      status = at("checkout_layout_activated", { name: title(item) });
    });
  }
  function askRemove(item: CheckoutLayoutItem) {
    removeFailure = "";
    removing = item;
  }
  async function remove(item: CheckoutLayoutItem) {
    removeFailure = "";
    await run(async () => {
      try {
        await deleteCheckoutLayout(api, item.key);
      } catch {
        // The dialog covers the page: the reason belongs where the button is.
        removeFailure = at("checkout_layout_delete_failed");
        return;
      }
      items = (items || []).filter((entry) => entry.key !== item.key);
      if (activeKey === item.key) activeKey = null;
      removing = null;
      status = at("checkout_layout_deleted", { name: title(item) });
    });
    if (!removeFailure) void focusLibrary();
  }
  function download(layout: CheckoutLayout) {
    downloadJsonFile(layout, layoutFileName(layout));
  }
  async function importFile(event: Event) {
    const field = event.currentTarget;
    if (!(field instanceof HTMLInputElement) || !field.files?.length) return;
    const file = field.files[0];
    field.value = "";
    const parsed = parseLayoutFile(await file.text());
    if ("error" in parsed) {
      status = "";
      failure =
        parsed.error === "checkout_layout_import_not_json"
          ? at("checkout_layout_import_not_json")
          : at("checkout_layout_import_not_layout");
      return;
    }
    void run(async () => {
      const { item: created, missingPictures } = await importCheckoutLayout(api, parsed.layout);
      upsert(created);
      status = at("checkout_layout_imported", { name: title(created) });
      if (missingPictures) {
        status += `. ${at("checkout_layout_import_pictures", { count: missingPictures })}`;
      }
    });
  }
  function openCreate() {
    createBase = "showcase";
    createName = "";
    creating = true;
  }
  function submitCreate() {
    const base = (items || []).find((item) => item.key === createBase);
    if (!base) return;
    const name = oneName(createName.trim(), currentLang);
    copy(base, Object.keys(name).length ? name : copyName(base));
  }
</script>

<section
  id="appearance-checkout"
  tabindex="-1"
  class="cb-library"
  aria-labelledby="cb-library-title"
  data-checkout-layouts
  bind:this={library}
>
  <BuilderLibraryToolbar
    size="md"
    class="cb-library-title"
    title={at("checkout_layout_library_title")}
    titleId="cb-library-title"
    count={items?.length}
  >
    {#snippet actions()}
      <AdminButton
        size="sm"
        variant="primary"
        data-library-create
        disabled={busy || !items}
        onclick={openCreate}><Plus size={15} />{at("checkout_layout_create")}</AdminButton
      >
      <FileInput
        class="sr-only"
        accept="application/json,.json"
        tabindex={-1}
        aria-hidden="true"
        bind:element={importInput}
        onchange={importFile}
      />
      <AdminButton size="sm" disabled={busy || !items} onclick={() => importInput?.click()}
        ><Upload size={14} />{at("checkout_layout_import")}</AdminButton
      >
      <AdminButton size="sm" onclick={() => (guideOpen = true)}
        ><FileText size={14} />{at("checkout_layout_guide")}</AdminButton
      >
    {/snippet}
  </BuilderLibraryToolbar>
  {#if status}<p class="cb-library-status" role="status">{status}</p>{/if}
  {#if failure}<p class="cb-library-error" role="alert">{failure}</p>{/if}
  {#if loadFailed}
    <AdminEmptyState role="alert" title={at("checkout_layout_load_failed")}>
      {#snippet actions()}
        <AdminButton size="sm" onclick={() => void load().then(openRequested)}
          >{at("retry")}</AdminButton
        >
      {/snippet}
    </AdminEmptyState>
  {:else if !items}
    <AdminEmptyState>{at("loading")}</AdminEmptyState>
  {:else}
    <div
      class="cb-library-grid"
      role="group"
      aria-labelledby="cb-library-title"
      onpointerenter={parts.load}
      onfocusin={parts.load}
    >
      {#each items as item (item.key)}
        <CheckoutLayoutCard
          {at}
          {item}
          {busy}
          name={title(item)}
          description={description(item)}
          source={source(item)}
          active={effectiveActive === item.key}
          onpreview={() => {
            ensureTariffs();
            previewScenario = "first_purchase";
            previewing = item;
          }}
          onactivate={() => activate(item)}
          ontune={() => tune(item)}
          oncopy={() => copy(item)}
          onexport={() => download(item.layout)}
          ondelete={() => askRemove(item)}
        />
      {/each}
    </div>
  {/if}
</section>

<CheckoutLayoutEditor
  {at}
  {api}
  {labels}
  {currentLang}
  item={editing}
  {initialSetting}
  templates={readable}
  {store}
  tariffs={tariffRows}
  tariffsLoading={tariffsStore.tariffsLoading}
  {tariffsFailed}
  onretry={() => void loadTariffs()}
  onpictures={() => void load()}
  themes={themesStore.savedThemesCatalog}
  onmovelooks={(looks) => tariffsStore.setTariffAppearances(looks)}
  {previewTariffs}
  onclose={() => {
    const key = editing?.key;
    editing = null;
    void focusLibrary(key);
  }}
  onsaved={(item) => {
    upsert(item);
    initialSetting = "";
    editing = item;
  }}
  active={effectiveActive}
  ownName={copyName}
  onactive={(key) => (activeKey = key)}
  onexport={download}
/>

<Dialog
  open={Boolean(asking)}
  title={asking ? at("checkout_layout_own_exists_title", { name: title(asking.item) }) : ""}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  onclose={() => (asking = null)}
>
  {#if asking}
    <p class="cb-dialog-text is-main" data-own-exists>
      {at("checkout_layout_own_exists_text", { own: title(asking.own) })}
    </p>
    <p class="cb-dialog-text">
      {at("checkout_layout_own_exists_note", { name: title(asking.item) })}
    </p>
  {/if}
  {#snippet footer()}
    {const choice = $derived(asking)}
    <div class="cb-dialog-actions">
      {#if choice}
        <AdminButton onclick={() => answer(choice.item)}
          >{at("checkout_layout_own_exists_fresh")}</AdminButton
        >
        <AdminButton variant="primary" onclick={() => answer(choice.own)}
          >{at("checkout_layout_own_exists_open", { own: title(choice.own) })}</AdminButton
        >
      {/if}
    </div>
  {/snippet}
</Dialog>

<Dialog
  open={Boolean(previewing)}
  title={previewing ? at("checkout_layout_preview_title", { name: title(previewing) }) : ""}
  class="admin-dialog cb-preview-dialog"
  closeLabel={at("close")}
  onclose={() => (previewing = null)}
>
  {#if previewing}
    {#if !CheckoutPreviewPane}<AdminEmptyState>{at("loading")}</AdminEmptyState>{/if}
    <CheckoutPreviewPane
      {at}
      {labels}
      layout={previewing.layout}
      language={currentLang}
      tariffs={previewTariffs}
      description={store.shownDescription(currentLang)}
      fill
      bind:scenario={previewScenario}
    />
  {/if}
  {#snippet footer()}
    {const item = $derived(previewing)}
    <div class="cb-dialog-actions">
      {#if item}
        <AdminButton
          variant="primary"
          onclick={() => {
            previewing = null;
            tune(item);
          }}><Sliders size={14} />{at("checkout_layout_tune")}</AdminButton
        >
      {/if}
    </div>
  {/snippet}
</Dialog>

<Dialog
  open={Boolean(removing)}
  title={at("checkout_layout_delete")}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  onclose={() => (removing = null)}
>
  <p class="cb-dialog-text">
    {at(
      removing && effectiveActive === removing.key
        ? "checkout_layout_delete_active_confirm"
        : "checkout_layout_delete_confirm",
      { name: removing ? title(removing) : "" }
    )}
  </p>
  {#if removeFailure}<p class="cb-library-error" role="alert">{removeFailure}</p>{/if}
  {#snippet footer()}
    <div class="cb-dialog-actions">
      <AdminButton onclick={() => (removing = null)}>{at("cancel")}</AdminButton>
      <AdminButton
        variant="danger"
        disabled={busy}
        onclick={() => removing && void remove(removing)}
        ><Trash2 size={14} />{at("checkout_layout_delete")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<Dialog
  open={creating}
  title={at("checkout_layout_create")}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  onclose={() => (creating = false)}
>
  <form
    class="cb-create"
    id="cb-create-form"
    onsubmit={(event) => {
      event.preventDefault();
      submitCreate();
    }}
  >
    <AdminField label={at("checkout_layout_create_base")}
      ><AdminSelect
        value={createBase}
        items={readable.map((item) => ({ value: item.key, label: title(item) }))}
        ariaLabel={at("checkout_layout_create_base")}
        onValueChange={(value) => (createBase = value)}
      /></AdminField
    >
    <AdminField label={at("checkout_layout_name")}
      ><Input
        bind:value={createName}
        maxlength={CHECKOUT_NAME_LIMIT}
        placeholder={createPlaceholder}
      /></AdminField
    >
  </form>
  {#snippet footer()}
    <div class="cb-dialog-actions">
      <AdminButton onclick={() => (creating = false)}>{at("cancel")}</AdminButton>
      <AdminButton type="submit" form="cb-create-form" variant="primary" disabled={busy}
        ><Plus size={14} />{at("checkout_layout_create_submit")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<Dialog
  open={guideOpen}
  title={at("checkout_layout_guide")}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  onclose={() => (guideOpen = false)}
>
  <ol class="cb-guide">
    <li>{at("checkout_layout_guide_copy")}</li>
    <li>{at("checkout_layout_guide_edit")}</li>
    <li>{at("checkout_layout_guide_activate")}</li>
    <li>{at("checkout_layout_guide_share")}</li>
  </ol>
</Dialog>

<style>
  .cb-library {
    position: relative;
    display: grid;
    gap: 16px;
    min-width: 0;
    padding-top: 8px;
    color: var(--admin-text);
  }
  .cb-library-status,
  .cb-library-error {
    margin: 0;
    font-size: 13px;
  }
  .cb-library-status {
    color: var(--success);
  }
  .cb-library-error {
    color: var(--danger);
  }
  /* A card is wide enough for its buttons in one row: preview, activate, customize, more. */
  .cb-library-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(292px, 100%), 1fr));
    gap: 16px;
  }
  .cb-dialog-text {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
  }
  .cb-dialog-text.is-main {
    color: var(--admin-text);
    font-size: 14px;
  }
  .cb-dialog-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
  @media (max-width: 480px) {
    .cb-dialog-actions > :global(.admin-btn) {
      flex: 1 1 auto;
    }
  }
  .cb-create {
    display: grid;
    gap: 12px;
  }
  .cb-guide {
    display: grid;
    gap: 8px;
    margin: 0;
    padding-left: 20px;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
  }
  /* The dialog takes the available height and the preview fills its body, so
     the phone frame is sized by what is left between the header and the
     action buttons instead of running under them. */
  :global(.dialog-card.admin-dialog.cb-preview-dialog) {
    width: min(440px, calc(100vw - 32px));
    height: min(var(--dialog-available-height, 100dvh), 980px);
    max-height: var(--dialog-available-height);
    transition: width 280ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  /* A computer is wide: the dialog grows to show it. */
  :global(.dialog-card.admin-dialog.cb-preview-dialog:has([data-device="desktop"])) {
    width: min(1328px, calc(100vw - 32px));
  }
  @media (prefers-reduced-motion: reduce) {
    :global(.dialog-card.admin-dialog.cb-preview-dialog) {
      transition: none;
    }
  }
  :global(.cb-preview-dialog > .dialog-body-scroll),
  :global(.cb-preview-dialog .dialog-body-scroll > .scroll-area__viewport) {
    height: 100%;
    min-height: 0;
  }
  /* The scroll area's content is a flex item: without `min-height: 0` it grows
     to the preview's own minimum and pushes the frame under the footer. */
  :global(.cb-preview-dialog .dialog-body-scroll > .scroll-area__viewport > div) {
    height: 100%;
    min-height: 0;
  }
</style>
