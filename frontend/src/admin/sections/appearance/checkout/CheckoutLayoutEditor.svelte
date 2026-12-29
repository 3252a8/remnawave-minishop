<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import { onDestroy, tick, untrack } from "svelte";
  import { ArrowLeft, Copy, Download, Save, Undo2 } from "$components/ui/icons.js";
  import {
    CHECKOUT_SCENARIOS,
    type CheckoutBlock,
    type CheckoutBlockType,
    type CheckoutLayout,
    type LocalizedText,
    type CheckoutScenario,
    type CheckoutTariffAppearance,
  } from "$lib/checkout/layout";
  import { isClassicCheckoutLayout, resolveCheckoutScenario } from "$lib/checkout/resolve";
  import { setTariffAppearance, withClassicSettings } from "$lib/admin/checkoutLayoutEditor";
  import { isDraftDirty, valueSignature } from "$lib/builder/draft";
  import {
    blockKeys,
    soldPeriodMonths,
    type KeptMark,
  } from "$lib/admin/checkoutLayoutEditorBlocks";
  import { orderContext, orderPlan, orderShop, type RemovedBlock } from "$lib/admin/checkoutOrder";
  import {
    knownFacts,
    showNewFacts,
    tariffAppearancesOf,
    tariffLooks,
  } from "$lib/admin/checkoutTariffLooks";
  import type { TariffAppearance } from "$lib/checkout/tariffAppearance.svelte";
  import {
    BASE_SCREEN,
    CHECKOUT_EDITOR_TABS,
    changedTabs,
    desktopWindow,
    errorMark,
    errorPlace,
    hasLegacyScreenStyle,
    isCheckoutScreen,
    markedPlace,
    screenBlocks,
    stepScreen,
    type CheckoutEditorStep,
    type CheckoutEditorTab,
    type CheckoutErrorMark,
    type CheckoutScreenPatch,
  } from "$lib/admin/checkoutScreens";
  import {
    dropScreenStyle,
    editSpecialStyle,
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
  import {
    CLASSIC_KEYS,
    type CheckoutStoreSettings,
  } from "$lib/admin/checkoutStoreSettings.svelte";
  import { previewCheckoutPlans, type CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
  import type { CheckoutFocus } from "../../../../webapp/checkout/checkoutFocus";
  import CheckoutBehaveTab from "./CheckoutBehaveTab.svelte";
  import CheckoutClassicScreen from "./CheckoutClassicScreen.svelte";
  import CheckoutCommonStep from "./CheckoutCommonStep.svelte";
  import BuilderConfirm from "../../../builder/BuilderConfirm.svelte";
  import BuilderShell from "../../../builder/BuilderShell.svelte";
  import CheckoutLookTab from "./CheckoutLookTab.svelte";
  import CheckoutOwnNote from "./CheckoutOwnNote.svelte";
  import { createOwnVersion, type OwnResult } from "$lib/admin/checkoutOwnVersion.svelte";
  import CheckoutOrderTab from "./CheckoutOrderTab.svelte";
  import { setMediaDraft } from "../media/mediaContext";
  import CheckoutPreviewPane from "./CheckoutPreviewPane.svelte";
  import { holdPlace } from "$lib/builder/holdPlace";
  import { revealInColumn, revealSetting } from "$lib/builder/reveal";
  import { createPreviewSize } from "$lib/builder/previewSize.svelte";
  import CheckoutScreenRail from "./CheckoutScreenRail.svelte";
  import CheckoutTakeDialog from "./CheckoutTakeDialog.svelte";
  import CheckoutWindowTab from "./CheckoutWindowTab.svelte";
  import CheckoutStageTab from "./CheckoutStageTab.svelte";
  import CheckoutSpecialStyleStep from "./CheckoutSpecialStyleStep.svelte";
  import type { ThemeCatalog } from "$lib/admin/appearanceOptions";
  import { resolveWindowStyle } from "$lib/checkout/specialStyle";
  import { themeStyleChoice } from "$lib/theme/looks";
  import { localizedThemeName } from "$lib/webapp/themeStyle";
  import { checkoutFailureMessage } from "./checkoutFailure";
  import { layoutName, type CheckoutLabels, type TariffRow } from "./checkoutLabels";

  let {
    at,
    api,
    labels,
    item,
    initialSetting = "",
    templates = [],
    store = null,
    tariffs,
    tariffsLoading = false,
    tariffsFailed = false,
    previewTariffs = null,
    currentLang = "ru",
    active = "classic",
    ownName,
    onclose,
    onsaved,
    onactive,
    onexport,
    onretry,
    onpictures,
    themes = null,
    onmovelooks,
  }: {
    at: Translate;
    api: AdminApi;
    labels: CheckoutLabels;
    item: CheckoutLayoutItem | null;
    initialSetting?: string;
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
    /** The template the shop shows. */
    active?: string;
    /** The name a template made from a built-in starts with. */
    ownName: (item: CheckoutLayoutItem) => LocalizedText;
    onclose: () => void;
    onsaved: (item: CheckoutLayoutItem) => void;
    /** The shop shows another template now: `null` is classic. */
    onactive?: (key: string | null) => void;
    onexport: (layout: CheckoutLayout) => void;
    /** Asks for the tariffs again. */
    onretry?: () => void;
    /** An uploaded picture is gone from every template. */
    onpictures?: () => void;
    /** The shop's themes: «Show in a theme» draws the window in one of them. */
    themes?: ThemeCatalog | null;
    /** Gives the shop's tariffs these looks; true when the tariffs were saved. */
    onmovelooks?: (looks: Record<string, TariffAppearance>) => Promise<boolean>;
  } = $props();

  // Every change makes a new template; its blocks keep their identity in between.
  let template = $state.raw<EditedTemplate | null>(null);
  const draft = $derived(template?.layout ?? null);
  // The template as it is stored: what differs from it is not saved yet.
  let stored = $state.raw<CheckoutLayout | null>(null);
  const savedSignature = $derived(valueSignature(stored));
  let openedKey = $state("");
  let busy = $state(false);
  let error = $state.raw<{ message: string; mark: CheckoutErrorMark | null } | null>(null);
  let notice = $state("");
  // The built-in this template was just made from, and what the shop shows since.
  const own = createOwnVersion({
    api: () => api,
    active: () => active,
    nameOf: (key) =>
      layoutName(labels, key, templates.find((entry) => entry.key === key)?.name, currentLang),
    onactive: (key) => onactive?.(key),
  });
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
    /** Which of the controls so named was pressed. */
    nth: number;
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
  // A picture deleted from the media library, here or in another editor, leaves the
  // template being edited as the server left the stored ones.
  $effect(() => pictures.onremoved(forgetPicture));
  setMediaDraft(() =>
    draft && item
      ? { key: item.key, title, has: (url: string) => uploadedPictures(draft).has(url) }
      : null
  );
  let focus = $state.raw<CheckoutFocus | null>(null);
  let head = $state<HTMLElement | null>(null);
  let middle = $state<HTMLElement | null>(null);
  let alert = $state<HTMLElement | null>(null);
  let previewPane = $state<HTMLElement | null>(null);
  const size = createPreviewSize(() => previewPane);
  /** The library theme the preview draws the window in; empty: the editor's own frame. */
  let previewTheme = $state("");
  /** The theme the style step speaks of: the previewed one, else the shop's. */
  const styleTheme = $derived.by(() => {
    const key = previewTheme || themes?.default_theme || "";
    const entry = themes?.themes.find((theme) => theme.key === key);
    if (!entry) return null;
    return {
      name: localizedThemeName(entry, currentLang) || key,
      style: resolveWindowStyle({ special: null, theme: themeStyleChoice(entry) }),
    };
  });

  $effect.pre(() => {
    const key = item ? `${item.key}:${item.updated_at || ""}` : "";
    if (key === openedKey) return;
    openedKey = key;
    // Nothing of a built-in is ever changed: it opens as the template its changes will make.
    template = item
      ? openTemplate(item.builtin ? { ...item.layout, name: ownName(item) } : item.layout)
      : null;
    stored = template?.layout ?? null;
    if (item) void pictures.load();
    opening = {};
    visited = visits();
    replaced = null;
    confirmUnread = false;
    error = null;
    notice = "";
    own.reset();
    step = CLASSIC_KEYS.includes(initialSetting) ? BASE_SCREEN : "template";
    tab = "window";
    openPart = null;
    openTariff = undefined;
    origin = null;
    focus = null;
    taking = false;
    previewOpen = false;
    size.reset();
  });

  // A built-in is changed like any other template, and saved as a new one of the shop's
  // own. Classic's few choices and the description are store settings: they are saved
  // where they are.
  const builtin = $derived(Boolean(item?.builtin));
  const classic = $derived(Boolean(item) && isClassicCheckoutLayout(item?.layout));
  // «Move to Tariffs»: the template's tariff looks go to the tariffs, then leave the draft.
  let looksKept = $state("");
  let movingLooks = $state(false);
  const looksMovable = $derived(
    Boolean(onmovelooks && draft && !classic && item) &&
      looksKept !== item?.key &&
      Object.keys(tariffAppearancesOf(draft?.tariffs || {}, tariffs)).length > 0
  );
  async function moveLooks() {
    if (!template || !draft || !onmovelooks || movingLooks) return;
    movingLooks = true;
    try {
      const moved = await onmovelooks(tariffAppearancesOf(draft.tariffs, tariffs));
      if (moved) change(editShared(template, { tariffs: {} }));
    } finally {
      movingLooks = false;
    }
  }
  const shown = $derived(draft);
  // As the server, the preview gives the place of a picture the shop lost to another one.
  const absent = $derived(draft ? pictures.missing(draft) : new Set<string>());
  const layoutDirty = $derived(isDraftDirty(draft, savedSignature));
  // Classic shows the store's choices until something of its own is changed; from then
  // on its changes make a template of the shop's own, which starts from what it showed.
  $effect(() => {
    if (!classic || !store?.ready) return;
    const settings = {
      methodsMode: store.methodsMode,
      addonsExpanded: store.addonsExpanded,
      valueAnimation: store.valueAnimation,
    };
    untrack(() => {
      if (!template || layoutDirty) return;
      const next = withClassicSettings(template.layout, settings);
      if (valueSignature(next) === savedSignature) return;
      template = openTemplate(next);
      stored = template.layout;
    });
  });
  const dirty = $derived(layoutDirty || Boolean(item && store?.dirty));
  const title = $derived(
    item ? layoutName(labels, item.key, draft?.name || item.name, currentLang) : ""
  );
  const screen = $derived<CheckoutScenario>(stepScreen(step));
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
    Boolean(draft) && !Object.values(draft?.name || {}).some((value) => Boolean(value?.trim()))
  );
  const hint = $derived.by(() => {
    if (step === "template") return classic ? "" : at("checkout_layout_template_note");
    if (step === "style") return at("checkout_layout_style_about");
    return step === BASE_SCREEN
      ? at("checkout_layout_screen_note_base")
      : at("checkout_layout_screen_note");
  });

  function change(next: EditedTemplate) {
    template = next;
    replaced = null;
    notice = "";
  }
  /** Replaces a lot at once, so it can be taken back with one tap. */
  function replace(next: EditedTemplate, message: string) {
    const before = template;
    if (!before) return;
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
    // Measure the clicked option before changing either the form or the preview columns.
    const device = value.window?.desktop ? "desktop" : "phone";
    if (value.window && size.beside && device !== size.device) holdPlace(middle);
    patchOn(screen, value);
    // A window is picked for one device: the preview turns to it, or nothing would change there.
    if (value.window) size.device = device;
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
  /** The server took it out of every template: what is open here follows. */
  function forgetPicture({ url }: CheckoutPicture) {
    const gone = new Set([url]);
    const without = (value: EditedTemplate) => ({
      ...value,
      layout: withoutPictures(value.layout, gone),
    });
    if (template) template = without(template);
    if (replaced) replaced = { ...replaced, template: without(replaced.template) };
    if (stored) stored = withoutPictures(stored, gone);
    onpictures?.();
  }
  /** The blocks that print prices of their own. */
  const PRICED: readonly CheckoutBlockType[] = ["periods", "strategy", "addons", "amount"];
  let stamp = 0;
  function point(type: CheckoutBlockType, index: number) {
    stamp += 1;
    focus = { type, index, stamp };
  }
  /** By steps the prices may be on another one: the preview turns to them, if none is in sight. */
  function showPrices() {
    if (!context || context.flow !== "steps") return;
    const drawn = document.querySelectorAll<HTMLElement>(".cb-preview .checkout [data-block]");
    const seen = [...drawn].some(
      ({ dataset, offsetParent }) =>
        offsetParent && PRICED.includes(dataset.block as CheckoutBlockType)
    );
    if (seen) return;
    const plan = orderPlan(blocks, context);
    const priced = [...plan.zones.flatMap((zone) => zone.rows), ...plan.after].find(
      (row) => !row.reason && PRICED.includes(row.block.type)
    );
    if (priced) point(priced.block.type, priced.ordinal);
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
    revealInColumn(middle, part);
    part?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
    const block = blocks[blockKeys(blocks).indexOf(key)];
    if (block) point(block.type, ordinal);
  }
  // A closed editor leaves no pending store settings behind for another form to save.
  onDestroy(() => store?.reset());
  function leave() {
    store?.reset();
    onclose();
  }
  /** To the step every screen shares, remembering the control that led there. */
  async function goToShared(control: string) {
    if (!isCheckoutScreen(step)) return;
    // The same control can be twice on a tab (a tariff's tile in the background and in
    // its part): the one pressed gets the focus back.
    const controls = [...(middle?.querySelectorAll<HTMLElement>(control) ?? [])];
    const nth = Math.max(0, controls.indexOf(document.activeElement as HTMLElement));
    const from = { screen: step, tab, part: openPart, top: middle?.scrollTop ?? 0, control, nth };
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
    const controls = middle?.querySelectorAll<HTMLElement>(from.control);
    (controls?.[from.nth] ?? controls?.[0])?.focus({ preventScroll: true });
  }
  /** From a tariff shown on a screen to its picture, colour and words. */
  async function editTariff(key: string) {
    await goToShared(`[data-tariff-look="${CSS.escape(key)}"]`);
    openTariff = key;
    await tick();
    const tariff = middle?.querySelector<HTMLElement>(`[data-tariff="${CSS.escape(key)}"]`) ?? null;
    revealInColumn(middle, tariff);
    tariff?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
  }
  /** From the description block to its text. */
  async function editDescription() {
    await goToShared("[data-edit-description]");
    const section = middle?.querySelector<HTMLElement>('[data-section="description"]') ?? null;
    revealInColumn(middle, section);
    const field =
      section?.querySelector<HTMLElement>("textarea:not(:disabled)") ??
      section?.querySelector<HTMLElement>("button");
    field?.focus({ preventScroll: true });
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
      if (changed && builtin) {
        await makeOwn(item, layout);
      } else if (changed) {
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
  /** The changes of a built-in become a new template, which takes its place in the shop. */
  async function makeOwn(source: CheckoutLayoutItem, layout: CheckoutLayout) {
    await own.make(source, layout, layout.name || ownName(source), (saved) => {
      const mine = (value: CheckoutLayout) => ({ ...value, key: saved.key, based_on: source.key });
      // The editor stays open on the new template, where it was.
      openedKey = `${saved.key}:${saved.updated_at || ""}`;
      stored = mine(layout);
      if (template) template = { ...template, layout: mine(template.layout) };
      void pictures.load();
      onsaved(saved);
    });
  }
  /** The shop shows the new template, or the built-in it came from again. */
  async function show(key: string, next: OwnResult) {
    if (busy) return;
    busy = true;
    error = null;
    try {
      await own.show(key, next);
    } catch {
      error = { message: at("checkout_layout_action_failed"), mark: null };
    } finally {
      busy = false;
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
      message: checkoutFailureMessage(at, labels, { code, path, detail }),
      mark: place ? errorMark(sent, path) : null,
    };
    const key =
      place && isCheckoutScreen(place.step) && place.block !== null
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
    if (target) revealInColumn(middle, middle?.querySelector<HTMLElement>(target) ?? null);
    // Save was disabled while the request ran, which dropped the focus.
    alert?.focus({ preventScroll: true });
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
      {themes}
      bind:theme={previewTheme}
      large={size.beside ? { on: size.large, toggle: size.toggle } : undefined}
    />
  {/if}
{/snippet}

<BuilderShell
  {at}
  open={Boolean(item && draft)}
  ready={Boolean(draft && shown && item && values && context)}
  {title}
  status={dirty ? at("checkout_layout_unsaved") : notice}
  {dirty}
  {busy}
  backLabel={at("checkout_layout_back")}
  previewLabel={at("checkout_layout_preview")}
  leave={{
    title: at("checkout_layout_leave_title"),
    text: at("checkout_layout_leave_text"),
    stay: at("checkout_layout_leave_stay"),
    discard: at("checkout_layout_leave_discard"),
  }}
  beside={size.beside}
  previewMode={size.large && size.beside ? "large" : size.wide ? "wide" : undefined}
  bind:previewOpen
  bind:head
  bind:aside={previewPane}
  attributes={{ "data-layout": item?.key, "data-builtin": builtin, "data-step": step }}
  {preview}
  focusOnOpen={!initialSetting}
  onleave={leave}
>
  {#snippet actions()}
    <AdminButton
      class="cb-head-button cb-head-export"
      disabled={!draft}
      title={at("checkout_layout_export")}
      aria-label={at("checkout_layout_export")}
      onclick={() => shown && onexport(shown)}
      ><Download size={16} /><span>{at("checkout_layout_export_short")}</span></AdminButton
    >
    <AdminButton
      variant="primary"
      class="cb-head-button"
      disabled={busy || !dirty || nameMissing}
      data-save
      onclick={save}
      ><Save size={16} />{busy
        ? at("btn_saving")
        : builtin && layoutDirty
          ? at("checkout_layout_save_own")
          : at("save")}</AdminButton
    >
  {/snippet}
  {#snippet rail()}
    <CheckoutScreenRail
      {at}
      {labels}
      {step}
      changed={changedScreens}
      special={Boolean(draft?.special_style?.enabled)}
      errorStep={failed?.step ?? null}
      compact={size.wide}
      onselect={(target) => void selectStep(target)}
    />
  {/snippet}
  {#snippet main()}
    {#if draft && shown && item && values && context}
      {#if errorMessage}<p class="cb-editor-alert" role="alert" tabindex="-1" bind:this={alert}>
          {errorMessage}
        </p>{/if}
      <div class="cb-editor-middle" bind:this={middle} {@attach revealSetting(initialSetting)}>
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
                : step === "style"
                  ? at("checkout_layout_step_style")
                  : labels.scenarios[step].label}
            </h2>
            {#if hint}<p>{hint}</p>{/if}
          </div>
          {#if isCheckoutScreen(step)}
            <AdminButton class="cb-head-button" data-take onclick={() => (taking = true)}
              ><Copy size={16} />{at("checkout_layout_take")}</AdminButton
            >
          {/if}
        </header>
        {#if builtin || own.madeFrom}
          {const from = $derived(own.madeFrom)}
          <CheckoutOwnNote
            {at}
            source={from ? layoutName(labels, from.key, from.name, currentLang) : title}
            own={layoutName(labels, "", draft.name, currentLang)}
            {classic}
            result={own.result}
            {busy}
            onactivate={() => item && void show(item.key, { kind: "activated" })}
            onrestore={() => from && void show(from.key, { kind: "restored" })}
          />
        {/if}
        {#if step === "template"}
          <CheckoutCommonStep
            {at}
            language={currentLang}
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
            {nameMissing}
            {descriptionHidden}
            errorPath={failed ? error?.mark?.path : ""}
            errorSection={failed?.step === "template" ? failed.section : null}
            onname={(name) => template && change(editShared(template, { name }))}
            ontariff={setTariff}
            moveLooks={looksMovable
              ? {
                  busy: movingLooks,
                  onmove: () => void moveLooks(),
                  onkeep: () => (looksKept = item?.key || ""),
                }
              : null}
            {tariffPlace}
            {onretry}
          />
        {:else if step === "style"}
          <CheckoutSpecialStyleStep
            {at}
            special={draft.special_style}
            theme={styleTheme}
            onchange={(special) => template && change(editSpecialStyle(template, special))}
          />
        {:else}
          {#if hasLegacyScreenStyle(draft, screen)}
            <p class="cb-change" role="status" data-legacy-style>
              <span>{at("checkout_layout_screen_style_legacy")}</span>
              <button
                type="button"
                data-drop-style
                onclick={() => template && change(dropScreenStyle(template, screen))}
                ><Undo2 size={15} aria-hidden="true" />{at(
                  "checkout_layout_screen_style_drop"
                )}</button
              >
            </p>
          {/if}
          {#if classic && step === BASE_SCREEN && store}<CheckoutClassicScreen
              {at}
              {labels}
              {store}
            />{/if}
          <Tabs.Root class="cb-tabs" value={tab} onValueChange={selectTab}>
            <Tabs.List class="cb-tabs-list" aria-label={at("checkout_layout_tabs")}>
              {#each CHECKOUT_EDITOR_TABS as name (name)}
                <Tabs.Trigger class="cb-tabs-trigger" value={name}
                  >{labels.tabs[name]}{#if changed[screen]?.[name]}<span class="cb-dot" data-changed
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
                <button type="button" data-restore onclick={resetShownTab}
                  ><Undo2 size={15} aria-hidden="true" />{at("checkout_layout_tab_restore")}</button
                >
              </p>
            {/if}
            <Tabs.Content value={tab} class="cb-tab-body" tabindex={-1} data-tab={tab}>
              {#if tab === "window"}
                <CheckoutWindowTab {at} {labels} {values} onpatch={patch} onprices={showPrices} />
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
                    error={failedBlock}
                    onchange={reorder}
                    ondelete={deleteBlock}
                    onopen={(key, ordinal) => void openLook(key, ordinal)}
                    onpoint={point}
                  />
                {/key}
              {:else if tab === "look"}
                <CheckoutStageTab
                  {at}
                  {pictures}
                  missing={absent.has(values.picture || "")}
                  {labels}
                  {values}
                  {looks}
                  onpatch={patch}
                  place={screenPlace}
                  ontariff={(key) => void editTariff(key)}
                />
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
                  error={failedBlock}
                  onchange={setBlocks}
                  onpatch={patch}
                  onpoint={point}
                  ondescription={store ? () => void editDescription() : undefined}
                  ontariff={(key) => void editTariff(key)}
                />
              {:else}
                <CheckoutBehaveTab {at} {labels} {values} onpatch={patch} />
              {/if}
            </Tabs.Content>
          </Tabs.Root>
        {/if}
      </div>
    {/if}
  {/snippet}
</BuilderShell>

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

<BuilderConfirm
  {at}
  open={confirmUnread}
  title={at("checkout_layout_unread_title")}
  text={at("checkout_layout_unread_text")}
  back={at("cancel")}
  action={at("checkout_layout_unread_save")}
  onclose={() => (confirmUnread = false)}
  onconfirm={() => void send(true)}
/>
