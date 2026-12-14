<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import { onDestroy, tick, untrack } from "svelte";
  import { ArrowLeft, Copy, Download, Eye, Save, Undo2 } from "$components/ui/icons.js";
  import {
    CHECKOUT_SCENARIOS,
    type CheckoutBlock,
    type CheckoutBlockType,
    type CheckoutLayout,
    type CheckoutScenario,
    type CheckoutTariffAppearance,
  } from "$lib/checkout/layout";
  import { isClassicCheckoutLayout, resolveCheckoutScenario } from "$lib/checkout/resolve";
  import {
    isLayoutDirty,
    layoutSignature,
    setTariffAppearance,
    withClassicSettings,
  } from "$lib/admin/checkoutLayoutEditor";
  import {
    blockKeys,
    soldPeriodMonths,
    type KeptMark,
  } from "$lib/admin/checkoutLayoutEditorBlocks";
  import { orderContext, orderShop, type RemovedBlock } from "$lib/admin/checkoutOrder";
  import { knownFacts, showNewFacts, tariffLooks } from "$lib/admin/checkoutTariffLooks";
  import {
    BASE_SCREEN,
    CHECKOUT_EDITOR_TABS,
    changedTabs,
    desktopWindow,
    errorMark,
    errorPlace,
    markedPlace,
    screenBlocks,
    type CheckoutEditorStep,
    type CheckoutEditorTab,
    type CheckoutErrorMark,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import {
    editBlocks,
    editSettings,
    editShared,
    openTemplate,
    resetTab,
    takeScreenFrom,
    type EditedTemplate,
  } from "$lib/admin/checkoutEdits";
  import {
    checkoutLayoutErrorCode,
    checkoutLayoutErrorPath,
    saveCheckoutLayout,
    type AdminApi,
    type CheckoutLayoutItem,
    type CheckoutPicture,
  } from "$lib/admin/checkoutLayoutsApi";
  import { createCheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { uploadedPictures, withoutPictures } from "$lib/admin/checkoutPictureFields";
  import type { Translate } from "$lib/webapp/types";
  import type { CheckoutStoreSettings } from "$lib/admin/checkoutStoreSettings.svelte";
  import { previewCheckoutPlans, type CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
  import type { CheckoutFocus } from "../../../../webapp/checkout/checkoutFocus";
  import CheckoutBehaveTab from "./CheckoutBehaveTab.svelte";
  import CheckoutClassicScreen from "./CheckoutClassicScreen.svelte";
  import CheckoutCommonStep from "./CheckoutCommonStep.svelte";
  import CheckoutConfirm from "./CheckoutConfirm.svelte";
  import CheckoutLookTab from "./CheckoutLookTab.svelte";
  import CheckoutOrderTab from "./CheckoutOrderTab.svelte";
  import CheckoutPictureDelete from "./CheckoutPictureDelete.svelte";
  import CheckoutPreviewPane from "./CheckoutPreviewPane.svelte";
  import { holdPlace } from "./holdPlace";
  import { createPreviewSize } from "./previewSize.svelte";
  import CheckoutScreenRail from "./CheckoutScreenRail.svelte";
  import CheckoutTakeDialog from "./CheckoutTakeDialog.svelte";
  import CheckoutWindowTab from "./CheckoutWindowTab.svelte";
  import { layoutName, type CheckoutLabels, type TariffRow } from "./checkoutLabels";

  let {
    at,
    api,
    labels,
    item,
    templates = [],
    store = null,
    tariffs,
    tariffsLoading = false,
    tariffsFailed = false,
    previewTariffs = null,
    currentLang = "ru",
    onclose,
    onsaved,
    oncopy,
    onexport,
    onretry,
    onpictures,
  }: {
    at: Translate;
    api: AdminApi;
    labels: CheckoutLabels;
    item: CheckoutLayoutItem | null;
    /** The whole library: a screen can take its design from any other template. */
    templates?: CheckoutLayoutItem[];
    /** Store settings this editor changes: the description and what classic has. */
    store?: CheckoutStoreSettings | null;
    tariffs: TariffRow[];
    tariffsLoading?: boolean;
    /** The catalog did not come: there is nothing to say about the shop's tariffs. */
    tariffsFailed?: boolean;
    /** The shop's catalog for the preview. */
    previewTariffs?: CheckoutPreviewTariffs | null;
    currentLang?: string;
    onclose: () => void;
    onsaved: (item: CheckoutLayoutItem) => void;
    oncopy: (item: CheckoutLayoutItem) => void;
    onexport: (layout: CheckoutLayout) => void;
    /** Asks for the tariffs again. */
    onretry?: () => void;
    /** An uploaded picture is gone from every template. */
    onpictures?: () => void;
  } = $props();

  // Every change makes a new template; its blocks keep their identity in between.
  let template = $state.raw<EditedTemplate | null>(null);
  const draft = $derived(template?.layout ?? null);
  // The template as it is stored: what differs from it is not saved yet.
  let stored = $state.raw<CheckoutLayout | null>(null);
  const savedSignature = $derived(layoutSignature(stored));
  let openedKey = $state("");
  let busy = $state(false);
  let error = $state.raw<{ message: string; mark: CheckoutErrorMark | null } | null>(null);
  let notice = $state("");
  let confirmClose = $state(false);
  let step = $state<CheckoutEditorStep>("template");
  let tab = $state<CheckoutEditorTab>("window");
  // The part open in "Look", by what it is (`blockKeys`): its place may change.
  let openPart = $state<string | null>(null);
  // The tariff open in "General": undefined until the owner opens or closes one.
  let openTariff = $state<string | null | undefined>(undefined);
  // Where the owner came to "General" from by a shortcut: the way back leads there.
  type Origin = { screen: CheckoutScenario; tab: CheckoutEditorTab; part: string | null } & {
    top: number;
    control: string;
  };
  let origin = $state.raw<Origin | null>(null);
  // A whole screen, a tab or own words were replaced, until the next change.
  let replaced = $state.raw<{ message: string; template: EditedTemplate } | null>(null);
  // This opening of the template: what comes late for another one is dropped.
  let opening = {};
  // What the owner tried on every screen meanwhile: blocks taken out, the mark a view
  // brought. Only the code that puts them back reads it.
  type Visit = {
    removed: Partial<Record<CheckoutBlockType, RemovedBlock>>;
    mark: KeptMark | null;
  };
  const visits = (): Record<CheckoutScenario, Visit> =>
    Object.fromEntries(
      CHECKOUT_SCENARIOS.map((name) => [name, { removed: {}, mark: null }])
    ) as unknown as Record<CheckoutScenario, Visit>;
  let visited = $state.raw(visits());
  let confirmUnread = $state(false);
  let taking = $state(false);
  let previewOpen = $state(false);
  const pictures = createCheckoutPictures(untrack(() => api));
  // The uploaded picture being deleted: what is known of it comes anew with the list.
  let removingUrl = $state("");
  const removing = $derived(pictures.items?.find(({ url }) => url === removingUrl) ?? null);
  let focus = $state.raw<CheckoutFocus | null>(null);
  let head = $state<HTMLElement | null>(null);
  let middle = $state<HTMLElement | null>(null);
  let alert = $state<HTMLElement | null>(null);
  let previewPane = $state<HTMLElement | null>(null);
  const size = createPreviewSize(() => previewPane);
  $effect.pre(() => {
    void size.wide;
    untrack(() => holdPlace(middle));
  });

  $effect.pre(() => {
    const key = item ? `${item.key}:${item.updated_at || ""}` : "";
    if (key === openedKey) return;
    openedKey = key;
    template = item ? openTemplate(item.layout) : null;
    stored = template?.layout ?? null;
    removingUrl = "";
    if (item) void pictures.load();
    opening = {};
    visited = visits();
    replaced = null;
    confirmUnread = false;
    error = null;
    notice = "";
    step = "template";
    tab = "window";
    openPart = null;
    openTariff = undefined;
    origin = null;
    focus = null;
    taking = false;
    previewOpen = false;
    size.reset();
  });

  // A built-in template is only copied. Classic's own choices and the
  // description are store settings, so those two are changed here as well.
  const readOnly = $derived(Boolean(item?.builtin));
  const classic = $derived(Boolean(item) && isClassicCheckoutLayout(item?.layout));
  const shown = $derived(
    draft && classic && store?.ready ? withClassicSettings(draft, store) : draft
  );
  // As the server, the preview gives the place of a picture the shop lost to another one.
  const absent = $derived(draft ? pictures.missing(draft) : new Set<string>());
  const layoutDirty = $derived(!readOnly && isLayoutDirty(draft, savedSignature));
  const dirty = $derived(layoutDirty || Boolean(item && store?.dirty));
  const title = $derived(
    item ? layoutName(labels, item.key, draft?.name || item.name, currentLang) : ""
  );
  const screen = $derived<CheckoutScenario>(step === "template" ? BASE_SCREEN : step);
  const values = $derived(shown ? resolveCheckoutScenario(shown, screen) : null);
  const blocks = $derived(draft ? screenBlocks(draft, screen) : []);
  // As the preview: the text in the language of the admin.
  const described = $derived(!store?.ready || Boolean(store.shownDescription(currentLang)));
  const context = $derived(
    values ? orderContext(values, orderShop(previewTariffs, described)) : null
  );
  const sources = $derived(templates.filter((entry) => entry.key !== item?.key));
  const shopPlans = $derived(previewCheckoutPlans(previewTariffs, currentLang));
  const shopOrder = $derived([...new Set(shopPlans.map((plan) => plan.tariff_key))]);
  const looks = $derived(draft ? tariffLooks(draft, tariffs, shopOrder, screen, absent) : []);
  const known = $derived(knownFacts(draft!, tariffs, shopPlans));
  // While a tariff is dressed, the preview shows that one.
  const dressed = $derived(
    step === "template" && !classic
      ? ((openTariff === undefined ? tariffs[0]?.key : openTariff) ?? "")
      : ""
  );
  const soldMonths = $derived(soldPeriodMonths(previewTariffs));
  // A refused part has its mark until it is changed, wherever it moves meanwhile.
  const failed = $derived(error?.mark && draft ? markedPlace(draft, error.mark) : null);
  const errorMessage = $derived(error && (!error.mark || failed) ? error.message : "");
  const failedBlock = $derived(failed?.step === step ? failed.block : null);
  const changed = $derived(
    Object.fromEntries(
      CHECKOUT_SCENARIOS.map((name) => [name, draft ? changedTabs(draft, name) : null])
    ) as Record<CheckoutScenario, ReturnType<typeof changedTabs> | null>
  );
  const changedScreens = $derived(
    Object.fromEntries(
      CHECKOUT_SCENARIOS.map((name) => [name, Object.values(changed[name] || {}).some(Boolean)])
    ) as Record<CheckoutScenario, boolean>
  );
  // Purchase and renewal are the screens that can show the description.
  const descriptionHidden = $derived(
    Boolean(draft) &&
      !(["first_purchase", "renewal"] as const).some((target) =>
        screenBlocks(draft!, target).some((block) => block.type === "description")
      )
  );
  // Without any name the library card would show the technical key.
  const nameMissing = $derived(
    !readOnly &&
      Boolean(draft) &&
      !Object.values(draft?.name || {}).some((value) => Boolean(value?.trim()))
  );
  const hint = $derived.by(() => {
    if (step === "template") return classic ? "" : at("checkout_layout_template_note");
    if (classic) {
      return step === BASE_SCREEN
        ? at("checkout_layout_classic_screen_note_base")
        : at("checkout_layout_classic_screen_note");
    }
    return step === BASE_SCREEN
      ? at("checkout_layout_screen_note_base")
      : at("checkout_layout_screen_note");
  });

  $effect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  });

  function change(next: EditedTemplate) {
    if (readOnly) return;
    template = next;
    replaced = null;
    notice = "";
  }
  /** Replaces a lot at once, so it can be taken back with one tap. */
  function replace(next: EditedTemplate, message: string) {
    const before = template;
    if (!before || readOnly) return;
    change(next);
    for (const visit of Object.values(visited)) visit.mark = null;
    openPart = null;
    replaced = { message, template: before };
    void showTop("[data-undo]");
  }
  function undo() {
    if (!replaced) return;
    ({ template } = replaced);
    replaced = null;
    void showTop('[role="tab"][data-state="active"]');
  }
  function takeScreen(source: CheckoutLayoutItem) {
    taking = false;
    if (!template) return;
    const name = layoutName(labels, source.key, source.name, currentLang);
    replace(
      takeScreenFrom(template, screen, source.layout),
      at("checkout_layout_source_taken", { name })
    );
  }
  function resetShownTab() {
    if (template) replace(resetTab(template, screen, tab), at("checkout_layout_tab_restored"));
  }
  function setTariff(key: string, patch: Partial<CheckoutTariffAppearance>) {
    const row = tariffs.find((tariff) => tariff.key === key);
    if (!template || !draft) return;
    const next = setTariffAppearance(draft, key, patch, row?.legacyKeys);
    change(editShared(showNewFacts(template, patch, tariffs), { tariffs: next.tariffs }));
  }
  function patchOn(target: CheckoutScenario, value: CheckoutScreenPatch) {
    if (template) change(editSettings(template, target, value));
  }
  function patch(value: CheckoutScreenPatch) {
    patchOn(screen, value);
    // A window is picked for one device: the preview turns to it, or nothing would change there.
    if (value.window) size.device = value.window.desktop ? "desktop" : "phone";
  }
  /** A picture is uploaded for one tariff or one screen of this template, not for what is open then. */
  function ofThisTemplate<Value>(apply: (value: Value) => void) {
    const started = opening;
    return (value: Value) => {
      if (started === opening) apply(value);
    };
  }
  const tariffPlace = (key: string) =>
    ofThisTemplate((look: Partial<CheckoutTariffAppearance>) => setTariff(key, look));
  function screenPlace() {
    const target = screen;
    return ofThisTemplate((value: CheckoutScreenPatch) => patchOn(target, value));
  }
  function setBlocks(next: CheckoutBlock[]) {
    if (template) change(editBlocks(template, screen, next));
  }
  function reorder(next: CheckoutBlock[]) {
    openPart = null;
    setBlocks(next);
  }
  /** Own words cannot be added back, so taking them out can be undone. */
  function deleteBlock(type: CheckoutBlockType, next: CheckoutBlock[]) {
    if (!template) return;
    const message = at("checkout_layout_block_deleted", { block: labels.blocks[type] });
    replace(editBlocks(template, screen, next), message);
  }
  function askRemove(picture: CheckoutPicture) {
    removingUrl = picture.url;
    // Another administrator may have put it somewhere since the list came.
    void pictures.load();
  }
  /** The server took it out of every template: what is open here follows. */
  function forgetPicture({ url }: CheckoutPicture) {
    const gone = new Set([url]);
    const without = (value: EditedTemplate) => ({
      ...value,
      layout: withoutPictures(value.layout, gone),
    });
    removingUrl = "";
    if (template) template = without(template);
    if (replaced) replaced = { ...replaced, template: without(replaced.template) };
    if (stored) stored = withoutPictures(stored, gone);
    onpictures?.();
    void tick().then(() => {
      middle?.querySelector<HTMLElement>(".cb-picture-choice")?.focus({ preventScroll: true });
    });
  }
  let stamp = 0;
  function point(type: CheckoutBlockType, index: number) {
    stamp += 1;
    focus = { type, index, stamp };
  }
  async function selectStep(target: CheckoutEditorStep) {
    if (target === step) return;
    step = target;
    origin = null;
    openTariff = undefined;
    openPart = null;
    replaced = null;
    focus = null;
    await tick();
    middle?.scrollTo({ top: 0 });
  }
  function selectTab(value: string) {
    tab = value as CheckoutEditorTab;
    void tick().then(() => middle?.scrollTo({ top: 0 }));
  }
  /** From the order to the look of one part. */
  async function openLook(key: string, ordinal: number) {
    tab = "look";
    await tick();
    // Limits told by the tariff itself have no part: how they look is set with it.
    if (!middle?.querySelector(`[data-part="${key}"]`)) key = "tariffs";
    openPart = key;
    await tick();
    const part = middle?.querySelector<HTMLElement>(`[data-part="${key}"]`) ?? null;
    reveal(part);
    part?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
    const block = blocks[blockKeys(blocks).indexOf(key)];
    if (block) point(block.type, ordinal);
  }
  function requestClose() {
    if (busy) return;
    if (dirty) confirmClose = true;
    else leave();
  }
  // A closed editor leaves no pending store settings behind for another form to save.
  onDestroy(() => store?.reset());
  let afterLeave: (() => void) | undefined;
  function leave() {
    const next = afterLeave;
    afterLeave = undefined;
    confirmClose = false;
    store?.reset();
    onclose();
    next?.();
  }
  function stay() {
    afterLeave = undefined;
    confirmClose = false;
  }
  /** A copy starts from what is saved, so unsaved changes ask first. */
  function copy() {
    const source = item;
    if (!source || busy) return;
    if (!dirty) return oncopy(source);
    afterLeave = () => oncopy(source);
    requestClose();
  }
  /** To the step every screen shares, remembering the control that led there. */
  async function goToShared(control: string) {
    if (step === "template") return;
    const from = { screen: step, tab, part: openPart, top: middle?.scrollTop ?? 0, control };
    await selectStep("template");
    origin = from;
    await tick();
  }
  async function goBack() {
    const from = origin;
    if (!from) return;
    await selectStep(from.screen);
    tab = from.tab;
    openPart = from.part;
    await tick();
    middle?.scrollTo({ top: from.top });
    middle?.querySelector<HTMLElement>(from.control)?.focus({ preventScroll: true });
  }
  /** From a tariff shown on a screen to its picture, colour and words. */
  async function editTariff(key: string) {
    await goToShared(`[data-tariff-look="${CSS.escape(key)}"]`);
    openTariff = key;
    await tick();
    const tariff = middle?.querySelector<HTMLElement>(`[data-tariff="${CSS.escape(key)}"]`) ?? null;
    reveal(tariff);
    tariff?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
  }
  /** From the description block to its text. */
  async function editDescription() {
    await goToShared("[data-edit-description]");
    const section = middle?.querySelector<HTMLElement>('[data-section="description"]') ?? null;
    reveal(section);
    const field =
      section?.querySelector<HTMLElement>("textarea:not(:disabled)") ??
      section?.querySelector<HTMLElement>("button");
    field?.focus({ preventScroll: true });
  }
  function failureMessage(code: string, path: string, detail: string): string {
    if (code === "checkout_layout_builtin") return at("checkout_layout_builtin_readonly");
    if (code === "checkout_layout_partly_read") return at("checkout_layout_partly_read");
    if (code !== "checkout_layout_invalid") return at("checkout_layout_save_failed");
    const place = errorPlace(path);
    if (!place) return at("checkout_layout_invalid", { field: path || detail || "—" });
    if (place.step === "template") {
      const section =
        place.section === "looks"
          ? at("checkout_layout_section_looks")
          : at("checkout_layout_name");
      return at("checkout_layout_invalid_section", { section, field: path });
    }
    const name = labels.scenarios[place.step].label;
    return place.tab
      ? at("checkout_layout_invalid_screen", {
          screen: name,
          section: labels.tabs[place.tab],
          field: path,
        })
      : at("checkout_layout_invalid_screen_only", { screen: name, field: path });
  }
  function save() {
    if (!dirty || busy) return;
    // What a newer version wrote there and this one cannot read would be gone.
    if (layoutDirty && item?.state === "partial") confirmUnread = true;
    else void send();
  }
  async function send(replaceUnread = false) {
    if (!draft || !item || busy) return;
    confirmUnread = false;
    busy = true;
    error = null;
    const layout = draft;
    const changed = layoutDirty;
    try {
      if (changed) {
        const saved = await saveCheckoutLayout(api, item.key, layout, { replaceUnread });
        openedKey = `${saved.key}:${saved.updated_at || ""}`;
        // Only what was sent is saved: changes made meanwhile are still the editor's.
        stored = layout;
        void pictures.load();
        onsaved(saved);
      }
    } catch (cause) {
      busy = false;
      return refuse(cause, layout);
    }
    try {
      // A refusal is already on screen as a toast; the changes stay unsaved.
      if (!store?.dirty || (await store.save())) notice = at("checkout_layout_saved");
    } catch {
      const message = changed
        ? at("checkout_layout_settings_failed_only")
        : at("checkout_layout_settings_failed");
      error = { message, mark: null };
    } finally {
      busy = false;
    }
    await tick();
    if (error) alert?.focus({ preventScroll: true });
    // Save turns disabled once nothing is left to save, which drops the focus; keep the
    // keyboard in the dialog (Escape, Tab), but not away from a field somebody types in.
    else if (!head?.ownerDocument.activeElement?.closest(".cb-editor-dialog")) {
      head?.querySelector<HTMLElement>("[data-editor-back]")?.focus({ preventScroll: true });
    }
  }
  /** Shows why the template was not saved, and leads to the refused part. */
  async function refuse(cause: unknown, sent: CheckoutLayout) {
    const code = checkoutLayoutErrorCode(cause);
    const path = checkoutLayoutErrorPath(cause);
    const detail =
      cause && typeof cause === "object" && "message" in cause ? String(cause.message || "") : "";
    const place = code === "checkout_layout_invalid" ? errorPlace(path) : null;
    error = {
      message: failureMessage(code, path, detail),
      mark: place ? errorMark(sent, path) : null,
    };
    const key =
      place && place.step !== "template" && place.block !== null
        ? blockKeys(screenBlocks(sent, place.step))[place.block]
        : "";
    if (place) {
      step = place.step;
      origin = null;
      if (place.tab) tab = place.tab;
      openPart = place.tab === "look" ? key || null : null;
    }
    // The refused field may be far below the visible part of the page.
    await tick();
    const target = key
      ? `[data-part="${key}"], [data-key="${key}"]`
      : place?.section
        ? `[data-section="${place.section}"]`
        : "";
    if (target) reveal(middle?.querySelector<HTMLElement>(target) ?? null);
    // Save was disabled while the request ran, which dropped the focus.
    alert?.focus({ preventScroll: true });
  }
  function reducedMotion(): boolean {
    return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  }
  // Scrolls only the middle column: `scrollIntoView` would also scroll the admin page
  // behind the dialog and shift the whole dialog up with it.
  function reveal(target: HTMLElement | null) {
    if (!target || !middle) return;
    const tabs = middle.querySelector<HTMLElement>(".cb-tabs-list, .cb-return")?.offsetHeight ?? 0;
    const top = target.getBoundingClientRect().top - middle.getBoundingClientRect().top;
    middle.scrollTo({
      top: Math.max(0, middle.scrollTop + top - tabs - 12),
      behavior: reducedMotion() ? "auto" : "smooth",
    });
  }
  /** Back to the top of the tab, with the focus on the control that is there now. */
  async function showTop(selector: string) {
    await tick();
    middle?.scrollTo({ top: 0 });
    middle?.querySelector<HTMLElement>(selector)?.focus({ preventScroll: true });
  }
</script>

<svelte:window onkeydowncapture={size.closeLarge} />

{#snippet preview()}
  {#if shown}
    <CheckoutPreviewPane
      {at}
      {labels}
      layout={withoutPictures(shown, absent)}
      language={currentLang}
      tariffs={previewTariffs}
      tariff={dressed}
      description={store?.shownDescription(currentLang) || ""}
      scenario={screen}
      bind:device={size.device}
      scenarioChoice={false}
      fill
      {focus}
      large={size.beside ? { on: size.large, toggle: size.toggle } : undefined}
    />
  {/if}
{/snippet}

<Dialog
  open={Boolean(item && draft)}
  {title}
  class="admin-dialog cb-editor-dialog"
  portal
  mobileFullscreen
  closeLabel={at("close")}
  showCloseButton={false}
  onclose={requestClose}
>
  {#snippet headerContent()}
    <div class="cb-editor-head" bind:this={head}>
      <AdminButton
        size="icon"
        class="cb-head-button"
        data-editor-back
        title={at("checkout_layout_back")}
        aria-label={at("checkout_layout_back")}
        onclick={requestClose}><ArrowLeft size={18} /></AdminButton
      >
      <div class="cb-editor-title">
        <h2>{title}</h2>
        <span class="cb-editor-state" role="status"
          >{dirty ? at("checkout_layout_unsaved") : notice}</span
        >
      </div>
      <div class="cb-editor-actions">
        {#if !size.beside}
          <AdminButton class="cb-head-button" data-open-preview onclick={() => (previewOpen = true)}
            ><Eye size={16} />{at("checkout_layout_preview")}</AdminButton
          >
        {/if}
        <AdminButton
          class="cb-head-button cb-head-export"
          disabled={!draft}
          title={at("checkout_layout_export")}
          aria-label={at("checkout_layout_export")}
          onclick={() => shown && onexport(shown)}
          ><Download size={16} /><span>{at("checkout_layout_export_short")}</span></AdminButton
        >
        {#if readOnly}
          <AdminButton class="cb-head-button" disabled={!item || busy} onclick={copy}
            ><Copy size={16} />{at("checkout_layout_copy_edit")}</AdminButton
          >
        {/if}
        <AdminButton
          variant="primary"
          class="cb-head-button"
          disabled={busy || !dirty || nameMissing}
          onclick={save}><Save size={16} />{busy ? at("btn_saving") : at("save")}</AdminButton
        >
      </div>
    </div>
  {/snippet}
  {#if draft && shown && item && values && context}
    <div
      class="cb-editor"
      data-layout={item.key}
      data-readonly={readOnly}
      data-step={step}
      data-preview={size.large && size.beside ? "large" : size.wide ? "wide" : undefined}
    >
      <CheckoutScreenRail
        {at}
        {labels}
        {step}
        changed={changedScreens}
        plain={classic}
        errorStep={failed?.step ?? null}
        compact={size.wide}
        onselect={(target) => void selectStep(target)}
      />
      <div class="cb-editor-main">
        {#if errorMessage}<p class="cb-editor-alert" role="alert" tabindex="-1" bind:this={alert}>
            {errorMessage}
          </p>{/if}
        <div class="cb-editor-middle" bind:this={middle}>
          {#if origin}
            <div class="cb-return">
              <button type="button" data-return onclick={() => void goBack()}
                ><ArrowLeft size={16} aria-hidden="true" />{at("checkout_layout_return", {
                  screen: labels.scenarios[origin.screen].label,
                })}</button
              >
            </div>
          {/if}
          <header class="cb-screen-head">
            <div>
              <h2>
                {step === "template"
                  ? at("checkout_layout_step_template")
                  : labels.scenarios[step].label}
              </h2>
              {#if hint}<p>{hint}</p>{/if}
            </div>
            {#if !readOnly && step !== "template"}
              <AdminButton class="cb-head-button" data-take onclick={() => (taking = true)}
                ><Copy size={16} />{at("checkout_layout_take")}</AdminButton
              >
            {/if}
          </header>
          {#if readOnly && (step === "template" || !classic)}
            <p class="cb-note" data-readonly-note>
              {classic
                ? at("checkout_layout_classic_note")
                : at("checkout_layout_builtin_readonly")}
            </p>
          {/if}
          {#if step === "template"}
            <CheckoutCommonStep
              {at}
              {pictures}
              {labels}
              layout={draft}
              {store}
              {tariffs}
              shownLooks={looks}
              bind:openTariff
              {tariffsLoading}
              {tariffsFailed}
              {classic}
              {readOnly}
              {nameMissing}
              {descriptionHidden}
              errorPath={failed ? error?.mark?.path : ""}
              errorSection={failed?.step === "template" ? failed.section : null}
              onname={(name) => template && change(editShared(template, { name }))}
              ontariff={setTariff}
              {tariffPlace}
              {onretry}
              onremovepicture={askRemove}
            />
          {:else if classic}
            {#if step === BASE_SCREEN && store}<CheckoutClassicScreen {at} {labels} {store} />{/if}
          {:else}
            <Tabs.Root class="cb-tabs" value={tab} onValueChange={selectTab}>
              <Tabs.List class="cb-tabs-list" aria-label={at("checkout_layout_tabs")}>
                {#each CHECKOUT_EDITOR_TABS as name (name)}
                  <Tabs.Trigger class="cb-tabs-trigger" value={name}
                    >{labels.tabs[name]}{#if changed[screen]?.[name]}<span
                        class="cb-dot"
                        data-changed
                        ><span class="sr-only">{at("checkout_layout_screen_changed")}</span></span
                      >{/if}</Tabs.Trigger
                  >
                {/each}
              </Tabs.List>
              {#if replaced}
                <p class="cb-change" role="status" data-replaced>
                  <span>{replaced.message}</span>
                  <button type="button" data-undo onclick={undo}
                    ><Undo2 size={15} aria-hidden="true" />{at("checkout_layout_undo")}</button
                  >
                </p>
              {:else if changed[screen]?.[tab]}
                <p class="cb-change" data-differs>
                  <span
                    ><i class="cb-dot" aria-hidden="true"></i>{at(
                      "checkout_layout_tab_differs"
                    )}</span
                  >
                  {#if !readOnly}
                    <button type="button" data-restore onclick={resetShownTab}
                      ><Undo2 size={15} aria-hidden="true" />{at(
                        "checkout_layout_tab_restore"
                      )}</button
                    >
                  {/if}
                </p>
              {/if}
              <Tabs.Content value={tab} class="cb-tab-body" tabindex={-1} data-tab={tab}>
                {#if tab === "window"}
                  <CheckoutWindowTab
                    {at}
                    {pictures}
                    missing={absent.has(values.picture || "")}
                    {labels}
                    {values}
                    {looks}
                    disabled={readOnly}
                    onpatch={patch}
                    place={screenPlace}
                    ontariff={(key) => void editTariff(key)}
                    onremovepicture={askRemove}
                  />
                {:else if tab === "order"}
                  {#key screen}
                    <CheckoutOrderTab
                      {at}
                      {labels}
                      {blocks}
                      {context}
                      language={currentLang}
                      desktop={desktopWindow(values)}
                      memory={visited[screen].removed}
                      balance={Boolean(store?.balancePayment)}
                      disabled={readOnly}
                      error={failedBlock}
                      onchange={reorder}
                      ondelete={deleteBlock}
                      onopen={(key, ordinal) => void openLook(key, ordinal)}
                      onpoint={point}
                    />
                  {/key}
                {:else if tab === "look"}
                  <CheckoutLookTab
                    {at}
                    {labels}
                    {values}
                    {blocks}
                    {context}
                    language={currentLang}
                    visit={visited[screen]}
                    bind:open={openPart}
                    {looks}
                    {known}
                    {soldMonths}
                    {store}
                    disabled={readOnly}
                    error={failedBlock}
                    onchange={setBlocks}
                    onpatch={patch}
                    onpoint={point}
                    ondescription={store ? () => void editDescription() : undefined}
                    ontariff={(key) => void editTariff(key)}
                  />
                {:else}
                  <CheckoutBehaveTab {at} {labels} {values} disabled={readOnly} onpatch={patch} />
                {/if}
              </Tabs.Content>
            </Tabs.Root>
          {/if}
        </div>
      </div>
      {#if size.beside}
        <aside
          class="cb-editor-aside"
          aria-label={at("checkout_layout_preview")}
          bind:this={previewPane}
        >
          {@render preview()}
        </aside>
      {/if}
    </div>
  {/if}
</Dialog>

{#if draft}
  <CheckoutTakeDialog
    {at}
    {labels}
    open={taking}
    layout={draft}
    {screen}
    templates={sources}
    {currentLang}
    ontake={takeScreen}
    onclose={() => (taking = false)}
  />
{/if}

<Dialog
  open={previewOpen && !size.beside && Boolean(draft)}
  portal
  mobileFullscreen
  title={at("checkout_layout_preview")}
  class="admin-dialog cb-preview-over"
  closeLabel={at("close")}
  onclose={() => (previewOpen = false)}
>
  {@render preview()}
</Dialog>

<CheckoutPictureDelete
  {at}
  {labels}
  language={currentLang}
  {pictures}
  picture={removing}
  draft={removing && draft && item && uploadedPictures(draft).has(removing.url)
    ? { key: item.key, title }
    : null}
  onremoved={forgetPicture}
  onclose={() => (removingUrl = "")}
/>

<CheckoutConfirm
  {at}
  open={confirmUnread}
  title={at("checkout_layout_unread_title")}
  text={at("checkout_layout_unread_text")}
  back={at("cancel")}
  action={at("checkout_layout_unread_save")}
  onclose={() => (confirmUnread = false)}
  onconfirm={() => void send(true)}
/>

<CheckoutConfirm
  {at}
  open={confirmClose}
  title={at("checkout_layout_leave_title")}
  text={at("checkout_layout_leave_text")}
  back={at("checkout_layout_leave_stay")}
  action={at("checkout_layout_leave_discard")}
  danger
  onclose={stay}
  onconfirm={leave}
/>

<style>
  .cb-editor-head {
    display: flex;
    align-items: center;
    gap: 14px;
    width: 100%;
  }
  .cb-editor-title {
    flex: 1;
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0 14px;
    min-width: 0;
  }
  .cb-editor-title h2 {
    margin: 0;
    min-width: 0;
    font-size: 17px;
    font-weight: 650;
    overflow-wrap: anywhere;
  }
  .cb-editor-state {
    color: var(--admin-muted);
    font-size: 13px;
  }
  .cb-editor-actions {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  /* Phones: the name on the first line, the actions on the second. */
  @media (max-width: 620px) {
    .cb-editor-head {
      flex-wrap: wrap;
      gap: 10px 12px;
    }
    .cb-editor-title {
      display: grid;
    }
    .cb-editor-actions {
      flex-basis: 100%;
      flex-wrap: wrap;
      gap: 8px;
    }
    .cb-editor-actions > :global(.admin-btn) {
      flex: 1 1 auto;
      padding-inline: 8px;
    }
    .cb-editor-actions > :global(.cb-head-export) {
      flex: none;
      width: 44px;
      padding: 0;
    }
    .cb-editor-actions > :global(.cb-head-export span) {
      display: none;
    }
  }
  /* 320 px holds the words of three buttons, not their icons too. */
  @media (max-width: 360px) {
    .cb-editor-actions > :global(.admin-btn:not(.cb-head-export) svg) {
      display: none;
    }
  }
</style>
