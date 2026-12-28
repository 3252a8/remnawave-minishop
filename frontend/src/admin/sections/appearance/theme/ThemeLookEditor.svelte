<script lang="ts">
  import { untrack } from "svelte";
  import { AdminButton, AdminEmptyState } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { Images, Palette, Save, Type, Undo2 } from "$components/ui/icons.js";
  import type { ThemeEntry, ThemeVariant } from "$lib/admin/appearanceOptions";
  import { createCheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import { adminLoadErrorMessage } from "$lib/admin/errors";
  import { changedElsewhere } from "$lib/admin/themeBuilderApi";
  import { builderPreviewUrl } from "$lib/admin/themeEditor";
  import { heroPreview } from "$lib/admin/themeHeroEditor.svelte";
  import {
    LOOK_SECTIONS,
    lookBase,
    lookCatalog,
    lookDraft,
    lookOwnColors,
    lookValues,
    ownCount,
    readThemeLook,
    saveThemeLookAfresh,
    type LookSection,
    type OtherValue,
    type ThemeLook,
  } from "$lib/admin/themeLook";
  import { isDraftDirty, valueSignature } from "$lib/builder/draft";
  import { keyValue, setKey } from "$lib/builder/edits";
  import { revealSetting } from "$lib/builder/reveal";
  import { createPreviewSize } from "$lib/builder/previewSize.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import BuilderRail from "../../../builder/BuilderRail.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderShell from "../../../builder/BuilderShell.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import ThemeColorsStep from "./ThemeColorsStep.svelte";
  import ThemeGoogleFonts from "./ThemeGoogleFonts.svelte";
  import ThemeLogoCard from "./ThemeLogoCard.svelte";
  import ThemePreview from "./ThemePreview.svelte";
  import ThemeTransparencyRow from "./ThemeTransparencyRow.svelte";

  // «Colours and logo» of a theme of somebody else's: the theme stays the author's and
  // keeps its updates, the owner's colours, fonts and sizes lie over it (themeLook.ts).
  // The frame, the rows and the preview are the theme editor's.
  let {
    at,
    api,
    themeKey,
    themes,
    themeTitle,
    start = "colors",
    setting = "",
    onclose,
    onsaved,
  }: {
    at: Translate;
    api: AdminApi;
    themeKey: string;
    themes: ThemeEntry[];
    themeTitle: (theme: ThemeEntry) => string;
    start?: LookSection;
    /** A setting the settings search leads to: its row is in sight and has the focus. */
    setting?: string;
    onclose: () => void;
    onsaved: () => void | Promise<void>;
  } = $props();

  const EMPTY = { schema_version: 1, theme_api: 2 } as ThemeBuilder;
  const ICONS = { colors: Palette, type: Type, logo: Images };
  let look = $state.raw<ThemeLook | null>(null);
  let builder = $state.raw<ThemeBuilder>(EMPTY);
  let others = $state.raw<OtherValue[]>([]);
  let saved = $state("");
  let section = $state<LookSection>(untrack(() => start));
  let variant = $state<ThemeVariant>("dark");
  /** Why the window did not open; empty while it is open or on its way. */
  let loadFailed = $state("");
  let busy = $state(false);
  let failure = $state("");
  let notice = $state("");
  let previewOpen = $state(false);
  let aside = $state<HTMLElement | null>(null);
  const size = createPreviewSize(() => aside);
  const pictures = createCheckoutPictures(untrack(() => api));

  const entry = $derived(themes.find((theme) => theme.key === themeKey));
  const title = $derived(entry ? themeTitle(entry) : themeKey);
  const core = $derived(themes.find((theme) => theme.key === "dark"));
  const base = $derived(look && entry ? lookBase(look, entry, core) : undefined);
  const dirty = $derived(Boolean(look) && isDraftDirty({ builder, others }, saved));
  const count = $derived(ownCount(builder, others));
  const reset = $derived(at("theme_look_reset"));
  const catalogOf = (next: ThemeBuilder) =>
    look
      ? lookCatalog(themes, themeKey, look, lookValues(look, next, others))
      : { default_theme: themeKey, themes };
  const message = $derived({
    key: themeKey,
    catalog: catalogOf(builder),
    // The theme's own sheet comes with its entry, as in the shop.
    css: "",
    variant,
    screen: "home" as const,
    customer: heroPreview.state,
  });
  const groups = $derived([
    {
      items: LOOK_SECTIONS.map((id) => {
        const own = ownCount(builder, others, id);
        return {
          id,
          name: at(`theme_look_${id}`),
          line: own ? at("theme_look_own_count", { count: own }) : at("theme_look_as_author"),
          icon: ICONS[id],
          changed: own > 0,
        };
      }),
    },
  ]);

  $effect(() => {
    void pictures.load();
    heroPreview.state = "";
    void untrack(() => open());
  });
  /** `sent`: what was saved; what the owner changed while it was on its way stays a change. */
  async function open(sent = "") {
    loadFailed = "";
    try {
      const read = await readThemeLook(api, themeKey);
      const draft = lookDraft(read);
      if (!sent || valueSignature({ builder, others }) === sent) ({ builder, others } = draft);
      saved = valueSignature(draft);
      if (!look) variant = read.schemes[0];
      look = read;
    } catch (cause) {
      loadFailed = adminLoadErrorMessage(cause, at, at("theme_builder_load_failed"));
    }
  }
  function change(next: ThemeBuilder) {
    builder = next;
    failure = notice = "";
  }
  function resetAll() {
    change(EMPTY);
    others = [];
  }
  async function save() {
    if (!look || busy || !dirty) return;
    busy = true;
    failure = "";
    const sent = valueSignature({ builder, others });
    try {
      await saveThemeLookAfresh(api, themeKey, lookValues(look, builder, others), look);
      await onsaved();
      await open(sent);
      notice = at("theme_look_saved");
    } catch (cause) {
      failure = changedElsewhere(cause)
        ? at("theme_look_saved_elsewhere")
        : adminLoadErrorMessage(cause, at, at("theme_builder_save_failed"));
    } finally {
      busy = false;
    }
  }

  // The corners in pixels, as the author wrote them or the core's own.
  const radiusOf = (value: unknown) => {
    const pixels = Number.parseFloat(String(value ?? ""));
    return Number.isFinite(pixels) ? pixels : undefined;
  };
  const ownRadius = $derived(radiusOf(keyValue(builder, "style.tokens.radius")));
  const authorRadius = $derived(radiusOf(base?.tokens?.radius) ?? 8);
  const radius = $derived(ownRadius ?? authorRadius);
  const radiusStops = $derived(
    [...new Set([...Array.from({ length: 17 }, (_, step) => step * 2), authorRadius, radius])]
      .sort((a, b) => a - b)
      .map((step) => ({ value: String(step), label: `${step} px` }))
  );
  const tokens = $derived((base?.tokens ?? {}) as Record<string, unknown>);
  const transparency = $derived(keyValue(builder, "style.tokens.transparency"));
</script>

<svelte:window onkeydowncapture={size.closeLarge} />

{#snippet preview()}
  {#if look}
    <ThemePreview
      {at}
      src={builderPreviewUrl(window.location)}
      {message}
      bind:device={size.device}
      large={size.beside ? { on: size.large, toggle: size.toggle } : undefined}
    />
  {/if}
{/snippet}

<BuilderShell
  {at}
  open
  ready={Boolean(look)}
  title={at("theme_look_title", { theme: title })}
  status={dirty ? at("theme_builder_unsaved") : notice}
  {dirty}
  {busy}
  backLabel={at("theme_builder_back")}
  previewLabel={at("theme_builder_preview")}
  leave={{
    title: at("theme_builder_leave_title"),
    text: at("theme_look_leave_text"),
    stay: at("theme_builder_leave_stay"),
    discard: at("theme_builder_leave_discard"),
  }}
  beside={size.beside}
  previewMode={size.large && size.beside ? "large" : size.wide ? "wide" : undefined}
  bind:previewOpen
  bind:aside
  attributes={{ "data-theme-look": themeKey, "data-step": section }}
  focusOnOpen={!setting}
  {preview}
  onleave={onclose}
>
  {#snippet actions()}
    {#if count}<AdminButton class="cb-head-button" data-look-reset-all onclick={resetAll}
        ><Undo2 size={16} />{at("theme_look_reset_all")}</AdminButton
      >{/if}
    <AdminButton
      variant="primary"
      class="cb-head-button"
      disabled={busy || !dirty}
      data-save
      onclick={save}><Save size={16} />{busy ? at("btn_saving") : at("save")}</AdminButton
    >
  {/snippet}
  {#snippet rail()}
    <BuilderRail
      label={at("theme_builder_sections")}
      {groups}
      current={section}
      compact={size.wide}
      onselect={(id) => (section = id as LookSection)}
    />
  {/snippet}
  {#snippet main()}
    {#if failure}<p class="cb-editor-alert" role="alert">{failure}</p>{/if}
    <div class="cb-editor-middle" {@attach revealSetting(setting, "WEBAPP_FAVICON_USE_CUSTOM")}>
      <header class="cb-screen-head">
        <div>
          <h2>{at(`theme_look_${section}`)}</h2>
          <p>{at("theme_look_about")}</p>
        </div>
      </header>
      {#if look && base}
        {#if section === "colors"}
          <ThemeColorsStep
            {at}
            {builder}
            {base}
            bind:variant
            third={{
              schemes: look.schemes,
              names: entry ? lookOwnColors(entry, variant) : [],
              reset,
            }}
            onchange={change}
          />
          {#if others.length}
            <section class="cb-card cb-rows" data-section="look-others">
              <h3>{at("theme_look_others")}</h3>
              {#each others as item (item.scheme + item.name)}
                <BuilderSettingRow
                  label={item.name}
                  hint={item.scheme ? at(`theme_builder_scheme_${item.scheme}`) : ""}
                  reset={{
                    label: reset,
                    onclick: () => (others = others.filter((other) => other !== item)),
                  }}><code>{item.value}</code></BuilderSettingRow
                >
              {/each}
            </section>
          {/if}
        {:else if section === "type"}
          <ThemeGoogleFonts {at} {builder} third={{ tokens, reset }} onchange={change} />
          <section class="cb-card cb-rows" data-section="look-shape">
            <h3>{at("theme_look_shape")}</h3>
            <BuilderSettingRow
              label={at("theme_look_radius")}
              reset={ownRadius === undefined
                ? undefined
                : {
                    label: reset,
                    onclick: () => change(setKey(builder, "style.tokens.radius", undefined)),
                  }}
            >
              <BuilderStepSlider
                label={at("theme_look_radius")}
                value={String(radius)}
                items={radiusStops}
                onchange={(value) =>
                  change(
                    setKey(
                      builder,
                      "style.tokens.radius",
                      Number(value) === authorRadius ? undefined : `${value}px`
                    )
                  )}
              />
            </BuilderSettingRow>
            <ThemeTransparencyRow
              {at}
              value={transparency === undefined ? undefined : Number(transparency)}
              base={tokens.transparency === undefined ? undefined : Number(tokens.transparency)}
              reset={transparency === undefined
                ? undefined
                : {
                    label: reset,
                    onclick: () => change(setKey(builder, "style.tokens.transparency", undefined)),
                  }}
              onchange={(value) =>
                change(
                  setKey(
                    builder,
                    "style.tokens.transparency",
                    value === Number(tokens.transparency) ? undefined : value
                  )
                )}
            />
          </section>
        {:else}
          <ThemeLogoCard
            {at}
            {builder}
            {pictures}
            third={{ tokens, reset, catalog: catalogOf }}
            onchange={change}
          />
        {/if}
      {/if}
    </div>
  {/snippet}
</BuilderShell>

{#if loadFailed && !look}
  <Dialog
    open
    portal
    title={at("theme_builder_load_failed")}
    class="admin-dialog admin-dialog-compact"
    closeLabel={at("close")}
    {onclose}
  >
    <AdminEmptyState role="alert" title={loadFailed}>
      {#snippet actions()}
        <AdminButton size="sm" onclick={() => void open()}>{at("retry")}</AdminButton>
      {/snippet}
    </AdminEmptyState>
  </Dialog>
{/if}
