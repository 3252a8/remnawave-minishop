<script lang="ts">
  import { againstBase } from "$lib/admin/themeEditor";
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { THEME_SHELL_SETTINGS } from "$lib/theme/looks";
  import { THEME_FONTS, THEME_STYLE_SETTINGS } from "$lib/theme/styleSettings";
  import type { Translate } from "$lib/webapp/types";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { FileInput } from "$components/ui/index.js";
  import type { AdminApi } from "$lib/admin/checkoutLayoutsApi";
  import { PICTURE_MAX_BYTES } from "$lib/appearance/media/limits";
  import { uploadThemeFont } from "$lib/admin/themeBuilderApi";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import ThemeGoogleFonts from "./ThemeGoogleFonts.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import { SPACING_NAMES } from "$lib/theme/composition";
  import {
    CORE_INNER,
    commonBoundsOf,
    commonSpacingOf,
    commonSpacingShown,
    innerOf,
    innerSteps,
    spacingSteps,
    withCommonSpacing,
    withInner,
  } from "$lib/admin/themeSpacing";

  // Type, density and motion: settings of the whole shell, each a
  // value of the contract (lib/theme/looks.ts). The core's own value is the first.
  let {
    at,
    builder,
    baseLooks = {},
    section,
    api = undefined,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The admin's API: a font file of a role is uploaded to the media library. */
    api?: AdminApi;
    /** The base's own settings, by their name in `looks`. */
    baseLooks?: Record<string, string>;
    section: "type" | "motion";
    /** `words`: the step took a font file away, so it can be undone: no list offers it again. */
    onchange: (next: ThemeBuilder, words?: string) => void;
  } = $props();
  /** The core's point of a slider: «12 px · as in the core». */
  const coreLabel = (text: string) => at("theme_builder_spacing_core", { value: text });

  const STACKS: Record<string, string> = {
    system: "var(--font-sans, system-ui), sans-serif",
    theme: "var(--font-sans, system-ui), sans-serif",
    mono: "var(--font-mono, monospace)",
    serif: 'Georgia, "Times New Roman", serif',
    retro: "Tahoma, Verdana, sans-serif",
    grotesque: '"Arial Narrow", "Roboto Condensed", sans-serif',
    ui: "var(--font-sans, system-ui), sans-serif",
    ...Object.fromEntries(Object.entries(THEME_FONTS).map(([id, font]) => [id, font.stack])),
  };
  // The samples of the fonts the theme may load, as the Mini App loads them. They come from
  // Google, so the admin panel asks for them only when the owner wants to see them.
  let samples = $state(false);
  const FONTS_HREF = `https://fonts.googleapis.com/css2?${Object.values(THEME_FONTS)
    .map((font) => `family=${encodeURIComponent(font.google).replace(/%20/g, "+")}:wght@500;700`)
    .join("&")}&display=swap`;
  /** A font of the catalogue is named by itself; the core's stacks by the role's words. */
  const fontItems = (prefix: string, values: Readonly<Record<string, string>>) =>
    // A file of the theme's own is chosen by its upload below, not as a card.
    Object.keys(values)
      .filter((value) => value !== "file")
      .map((value) =>
        Object.hasOwn(THEME_FONTS, value)
          ? { value, label: at(`theme_builder_font_name_${value}`) }
          : { value, label: at(`${prefix}_${value}`), hint: at(`${prefix}_${value}_hint`) }
      );
  const items = (prefix: string, values: Readonly<Record<string, string>>) =>
    Object.keys(values).map((value) => ({
      value,
      label: at(`${prefix}_${value}`),
      hint: at(`${prefix}_${value}_hint`),
    }));
  // The name of each setting in the theme entry's `looks`, where the base keeps it.
  const LOOK_NAMES: Record<string, string> = {
    "style.type.ui": "font_ui",
    "style.type.display": "font_display",
    "style.type.buttons": "font_button",
    "style.type.menu": "font_menu",
    "style.motion": "motion",
  };
  const baseOf = (path: string, fallback: string) => baseLooks[LOOK_NAMES[path]] ?? fallback;
  const chosen = (path: string, fallback: string) => {
    const value = keyValue(builder, path) ?? baseOf(path, fallback);
    return typeof value === "object" ? "file" : String(value);
  };
  /** The font file a role has, "" for none. */
  const fileOf = (path: string) => {
    const value = keyValue(builder, path) as { file?: string } | string | undefined;
    return typeof value === "object" ? value.file || "" : "";
  };
  // The sign between the parts of a line («30 days · 5 devices»); a space draws none.
  const baseSeparator = "·";
  const separator = $derived(
    String(keyValue(builder, "style.tokens.separator") ?? baseSeparator) || " "
  );
  const separators = $derived([...new Set(["·", "•", "|", "/", "—", " ", separator])]);
  let uploading = $state("");
  let failures = $state<Record<string, string>>({});
  async function uploadFont(path: string, event: Event & { currentTarget: HTMLInputElement }) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    input.value = "";
    if (!file || !api) return;
    uploading = path;
    failures = { ...failures, [path]: "" };
    try {
      if (file.size > PICTURE_MAX_BYTES) throw { error: "theme_font_too_large" };
      // The server knows a font by its first bytes only: a damaged one would leave the
      // cabinet with another font and no word about it.
      await new FontFace("theme-font-check", await file.arrayBuffer()).load().catch(() => {
        throw { error: "theme_font_invalid" };
      });
      const url = await uploadThemeFont(api, file);
      onchange(setKey(builder, path, { file: url }));
    } catch (cause) {
      const code = String((cause as { error?: unknown })?.error || "");
      failures = {
        ...failures,
        [path]: at(
          code.startsWith("theme_font_")
            ? `theme_builder_${code}`
            : "theme_builder_font_file_failed"
        ),
      };
    } finally {
      uploading = "";
    }
  }
  const set = (path: string, fallback: string) => (value: string) =>
    onchange(setKey(builder, path, againstBase(value, baseOf(path, fallback))), fileLeft(path));
  const fileLeft = (path: string) => (fileOf(path) ? at("theme_builder_font_file_left") : "");
</script>

<svelte:head>
  {#if section === "type" && samples}<link rel="stylesheet" href={FONTS_HREF} />{/if}
</svelte:head>

{#if section === "type"}
  {#if !samples}
    <section class="cb-card" data-section="type-samples">
      <div class="cb-card-body">
        <p class="cb-note">{at("theme_builder_font_samples_note")}</p>
        <AdminButton size="sm" data-font-samples onclick={() => (samples = true)}
          >{at("theme_builder_font_samples_show")}</AdminButton
        >
      </div>
    </section>
  {/if}
  {#each [["ui", "style.type.ui", THEME_SHELL_SETTINGS.font_ui], ["display", "style.type.display", THEME_SHELL_SETTINGS.font_display], ["buttons", "style.type.buttons", THEME_STYLE_SETTINGS.font_button], ["menu", "style.type.menu", THEME_STYLE_SETTINGS.font_menu]] as const as [role, path, spec] (role)}
    <section class="cb-card" data-section={`type-${role}`}>
      <h3>{at(`theme_builder_font_${role}`)}</h3>
      <div class="cb-card-body">
        <BuilderOptionCards
          kind="font"
          label={at(`theme_builder_font_${role}`)}
          labelHidden
          value={chosen(path, spec.default)}
          items={fontItems(`theme_builder_font_${role}`, spec.values)}
          onchange={set(path, spec.default)}
        >
          {#snippet drawing(item)}
            <span
              class="theme-sample"
              style:font-family={STACKS[item.value]}
              style:font-weight={role === "display" || role === "buttons" ? 700 : 500}
              >{at("theme_builder_font_sample")}</span
            >
          {/snippet}
        </BuilderOptionCards>
        <div class="theme-font-file" data-font-file={role}>
          {#if fileOf(path)}
            <span class="cb-note">{at("theme_builder_font_file_set")}</span>
            <AdminButton
              size="sm"
              variant="ghost"
              onclick={() => onchange(setKey(builder, path, undefined), fileLeft(path))}
              >{at("theme_builder_font_file_remove")}</AdminButton
            >
          {/if}
          <FileInput
            accept=".woff2,.woff,.ttf,.otf,font/woff2,font/woff,font/ttf,font/otf"
            buttonLabel={uploading === path
              ? at("theme_builder_font_file_uploading")
              : at("theme_builder_font_file_upload")}
            emptyLabel={at("theme_builder_font_file_hint")}
            disabled={uploading === path || !api}
            onchange={(event) => uploadFont(path, event)}
          />
          {#if failures[path]}<p class="cb-note is-error" role="alert">{failures[path]}</p>{/if}
        </div>
      </div>
    </section>
  {/each}
  <section class="cb-card cb-rows" data-section="type-caps">
    <h3>{at("theme_builder_heading_caps")}</h3>
    <BuilderSettingRow label={at("theme_builder_heading_caps")}>
      <BuilderSegmented
        label={at("theme_builder_heading_caps")}
        labelHidden
        value={keyValue(builder, "style.type.caps") ? "caps" : "written"}
        items={["written", "caps"].map((value) => ({
          value,
          label: at(`theme_builder_caps_${value}`),
        }))}
        onchange={(value) =>
          onchange(setKey(builder, "style.type.caps", value === "caps" || undefined))}
      />
    </BuilderSettingRow>
  </section>
  <section class="cb-card cb-rows" data-section="type-separator">
    <h3>{at("theme_builder_separator")}</h3>
    <BuilderSettingRow
      label={at("theme_builder_separator")}
      hint={at("theme_builder_separator_hint")}
    >
      <BuilderSegmented
        label={at("theme_builder_separator")}
        labelHidden
        value={separator}
        items={separators.map((value) => ({
          value,
          label: value.trim() || at("theme_builder_separator_none"),
        }))}
        onchange={(value) =>
          onchange(
            setKey(builder, "style.tokens.separator", value === baseSeparator ? undefined : value)
          )}
      />
    </BuilderSettingRow>
  </section>
  <ThemeGoogleFonts {at} {builder} {onchange} />
{:else}
  <!-- The spacing of every screen; a screen's «Screen» tab may have its own. -->
  <section class="cb-card cb-rows" data-section="spacing">
    <h3>{at("theme_builder_spacing")}</h3>
    <div class="cb-card-body"><p class="cb-note">{at("theme_builder_spacing_hint")}</p></div>
    {#each SPACING_NAMES as name (name)}
      {const value = $derived(commonSpacingShown(builder, name))}
      <BuilderSettingRow
        label={at(`theme_builder_home_spacing_${name}`)}
        hint={at(`theme_builder_spacing_${name}_hint`)}
        reset={commonSpacingOf(builder, name) === undefined
          ? undefined
          : {
              label: at("theme_builder_spacing_reset"),
              onclick: () => onchange(withCommonSpacing(builder, name, undefined)),
            }}
      >
        <BuilderStepSlider
          label={at(`theme_builder_home_spacing_${name}`)}
          value={String(value)}
          items={spacingSteps(commonBoundsOf(name), value, coreLabel)}
          onchange={(next) => onchange(withCommonSpacing(builder, name, Number(next)))}
        />
      </BuilderSettingRow>
    {/each}
    <BuilderSettingRow
      label={at("theme_builder_spacing_inner")}
      hint={at("theme_builder_spacing_inner_hint")}
      reset={innerOf(builder) === CORE_INNER
        ? undefined
        : {
            label: at("theme_builder_spacing_reset"),
            onclick: () => onchange(withInner(builder, CORE_INNER)),
          }}
    >
      <BuilderStepSlider
        label={at("theme_builder_spacing_inner")}
        value={String(innerOf(builder))}
        items={innerSteps(coreLabel)}
        onchange={(next) => onchange(withInner(builder, Number(next)))}
      />
    </BuilderSettingRow>
  </section>
  <section class="cb-card cb-rows" data-section="motion">
    <h3>{at("theme_builder_motion")}</h3>
    <BuilderSettingRow label={at("theme_builder_motion")} hint={at("theme_builder_motion_hint")}>
      <BuilderSegmented
        label={at("theme_builder_motion")}
        labelHidden
        value={chosen("style.motion", THEME_SHELL_SETTINGS.motion.default)}
        items={items("theme_builder_motion", THEME_SHELL_SETTINGS.motion.values)}
        onchange={set("style.motion", THEME_SHELL_SETTINGS.motion.default)}
      />
    </BuilderSettingRow>
    <!-- The purchase windows: unset, each template keeps its own. -->
    {#each [["haptics", "style.haptics", THEME_SHELL_SETTINGS.haptics], ["animate_values", "style.animate_values", THEME_SHELL_SETTINGS.animate_values]] as const as [name, path, spec] (name)}
      <!-- Four or more choices take the panel's width: every name stays whole. -->
      <BuilderSettingRow
        label={at(`theme_builder_${name}`)}
        hint={at(`theme_builder_${name}_hint`)}
        wide={Object.keys(spec.values).length >= 3}
      >
        <BuilderSegmented
          label={at(`theme_builder_${name}`)}
          labelHidden
          value={String(keyValue(builder, path) ?? "")}
          items={[
            { value: "", label: at("theme_builder_as_template") },
            ...Object.keys(spec.values).map((value) => ({
              value,
              label: at(`theme_builder_${name}_${value}`),
            })),
          ]}
          onchange={(value) => onchange(setKey(builder, path, value || undefined))}
        />
      </BuilderSettingRow>
    {/each}
  </section>
{/if}

<style>
  .theme-sample {
    display: block;
    padding: 14px 6px;
    font-size: 18px;
    color: var(--admin-text);
    white-space: nowrap;
  }
  .theme-font-file {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-top: 10px;
  }
</style>
