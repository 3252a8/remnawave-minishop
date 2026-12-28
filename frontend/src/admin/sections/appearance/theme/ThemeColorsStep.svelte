<script lang="ts">
  import { ColorInput } from "$components/ui/index.js";
  import { getSettingsStore } from "$lib/admin/context";
  import type { ThemeEntry, ThemeVariant } from "$lib/admin/appearanceOptions";
  import {
    ADMIN_FALLBACKS,
    COLOR_GROUPS,
    COLOR_TOKENS,
    MENU_GROUNDS,
    QUIET_SURFACES,
    palettesOf,
    withSchemes,
    type ColorGroup,
  } from "$lib/admin/themeEditor";
  import { LOOK_ACCENTS, schemeColorsHex } from "$lib/admin/cssColor";
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import {
    BUTTON_TEXT,
    OWN_ACCENT,
    builderThemeEntry,
    onlyScheme,
    openingScheme,
  } from "$lib/theme/builderCompile";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";

  // The colours of the scheme being edited: a ready palette, the accent, and every
  // colour by its token. What is not set is the base theme's.
  let {
    at,
    builder,
    base,
    saved,
    variant = $bindable<ThemeVariant>("dark"),
    third,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The entry of the built-in base: its colours show what is not set. */
    base: ThemeEntry | undefined;
    /** The theme as saved: back to both schemes, it opens where this one does. */
    saved?: ThemeBuilder;
    variant?: ThemeVariant;
    /**
     * A theme of somebody else's («Colours and logo»): only its colours change, each has a
     * way back to the author's, and the colours its CSS names itself are listed too.
     */
    third?: { schemes: readonly ThemeVariant[]; names: readonly string[]; reset: string };
    /** `words`: the step replaced colours the owner chose by hand, so it can be undone. */
    onchange: (next: ThemeBuilder, words?: string) => void;
  } = $props();

  type Colors = Record<string, string> | undefined;
  const OWN = "own";
  // The schemes the theme has: both, or one (then the cabinet offers no choice of mode).
  const only = $derived(onlyScheme(builder));
  // Back to both, the scheme being edited stays the one it was.
  function setSchemes(value: string) {
    const schemes = value as "both" | "light" | "dark";
    onchange(withSchemes(builder, schemes, saved));
    if (schemes !== "both") variant = schemes;
  }
  const path = $derived(`style.variants.${variant}.tokens`);
  const own = $derived((keyValue(builder, path) as Record<string, string> | undefined) || {});
  /** Every colour the theme sets itself: for both schemes and for this one. */
  const set = $derived<Record<string, unknown>>({
    ...(keyValue(builder, "style.tokens") as Record<string, string> | undefined),
    ...own,
  });
  const baseTokens = $derived({
    ...((base?.tokens as Record<string, string>) || {}),
    ...(((base?.variants as Record<string, Record<string, string>> | undefined) || {})[variant] ||
      {}),
    // What the theme sets for both schemes: over the base, under the scheme's own.
    ...((keyValue(builder, "style.tokens") as Record<string, string> | undefined) || {}),
  });
  /**
   * The text over an accent of the theme's own, where the base's does not read on it: what is
   * drawn without a text of the owner's, so the base's own stays a choice there.
   */
  const drawnInk = $derived.by(() => {
    const bare = setKey(builder, `${path}.accent_contrast`, undefined);
    const variants = builderThemeEntry("", bare, base).variants as Record<string, Colors>;
    return variants?.[variant]?.accent_contrast;
  });
  /** What a colour is while the theme sets none for this scheme. */
  const unset = (name: string) =>
    (name === "accent_contrast" ? drawnInk : undefined) ?? baseTokens[name];
  const palettes = $derived(palettesOf(variant));
  // "Own": the base's colours with the owner's changes, while no ready palette matches.
  const chosenPalette = $derived(
    palettes.find((palette) =>
      Object.entries(palette.tokens).every(
        ([name, value]) =>
          name === "accent" ||
          // A palette chosen before it had the menu's colours, or the base's own, is that palette.
          ((name in MENU_GROUNDS || name in QUIET_SURFACES[variant]) && !(name in own)) ||
          (own[name] ?? unset(name)) === value
      )
    )?.id || OWN
  );
  const paletteItems = $derived([
    {
      value: OWN,
      label: at("theme_builder_palette_own"),
      hint: at(
        chosenPalette === OWN && COLOR_TOKENS.some((name) => name !== "accent" && set[name])
          ? "theme_builder_palette_own_set"
          : "theme_builder_palette_own_hint"
      ),
    },
    ...palettes.map((palette) => ({
      value: palette.id,
      label: at(`theme_builder_palette_${palette.id}`),
    })),
  ]);
  const look = $derived(
    String(keyValue(builder, "style.looks.surface") ?? (base?.looks as Colors)?.surface ?? "")
  );
  // A theme without an accent of its own takes the shop's main colour, unless it declines it.
  const settings = getSettingsStore();
  const shopAccent = $derived(
    base?.use_primary_accent === false
      ? ""
      : String(
          settings.settingsSections
            .flatMap((group) => group.fields)
            .find((field) => field.key === "WEBAPP_PRIMARY_COLOR")?.value || "#00fe7a"
        )
  );
  // An accent set for the scheme the theme opens in is the other's too, until it has its own.
  const opens = $derived(openingScheme(builder, base));
  const carriedAccent = $derived(
    variant === opens
      ? ""
      : String(keyValue(builder, `style.variants.${opens}.tokens.accent`) ?? "")
  );
  /** The accent the theme is drawn with while the scheme has these colours. */
  const accentWith = (tokens: Record<string, string>): string =>
    String(tokens.accent ?? unset("accent") ?? "") ||
    carriedAccent ||
    LOOK_ACCENTS[look]?.[variant] ||
    shopAccent;
  const shown = (name: string): string =>
    (name === "accent" ? accentWith(own) : String(own[name] ?? unset(name) ?? "")) ||
    // The admin takes the cabinet's colour where it has none of its own.
    (ADMIN_FALLBACKS[name] ? shown(ADMIN_FALLBACKS[name]) : "");

  // The picker takes HEX: borders and state colours are `rgba()` and `color-mix()`.
  const hex = $derived(
    schemeColorsHex(
      Object.fromEntries(
        [...COLOR_TOKENS, ...(third?.names ?? [])].map((name) => [name, shown(name)])
      )
    )
  );
  /** «Own» while it is chosen shows the colours the theme has now, else what it gives. */
  const ownColors = $derived(
    chosenPalette === OWN
      ? { bg: shown("bg"), border: shown("border"), panel: shown("panel") }
      : baseTokens
  );

  function setTokens(tokens: Record<string, string>, words = "") {
    onchange(setKey(builder, path, Object.keys(tokens).length ? tokens : undefined), words);
  }
  /**
   * The colours without what the move of a shop's settings wrote to keep its accent drawn as
   * it was (`settings_move.py`): another accent is drawn as in any theme of the editor.
   */
  function freed(tokens: Record<string, string>): Record<string, string> {
    if (!(OWN_ACCENT in tokens)) return tokens;
    const { [OWN_ACCENT]: _accent, [BUTTON_TEXT]: _text, accent_contrast: _ink, ...rest } = tokens;
    return rest;
  }
  function setToken(name: string, value: string) {
    const next = name === "accent" ? { ...freed(own) } : { ...own };
    if (value && value !== unset(name)) next[name] = value;
    else delete next[name];
    setTokens(next);
  }
  const paletteTokens = (id: string): Record<string, string> =>
    palettes.find((item) => item.id === id)?.tokens ?? {};
  /** The colours of the scheme once a palette is chosen: what its card shows and gives. */
  function withPalette(id: string): Record<string, string> {
    const palette = paletteTokens(chosenPalette);
    // The colours of the palette left go with it; of the base's own, the owner's accent stays.
    // So does the tone a moved theme gave the scheme: a palette is made for the scheme's own.
    const kept = Object.fromEntries(
      Object.entries(freed(own)).filter(
        ([name, value]) =>
          palette[name] !== value && name !== "color_scheme" && (id !== OWN || name === "accent")
      )
    );
    return { ...kept, ...paletteTokens(id) };
  }
  function choosePalette(id: string) {
    const palette = paletteTokens(chosenPalette);
    const tokens = withPalette(id);
    const lost = Object.entries(own).some(
      ([name, value]) => tokens[name] !== value && palette[name] !== value
    );
    setTokens(
      tokens,
      lost
        ? at("theme_builder_palette_replaced", {
            name: paletteItems.find((item) => item.value === id)?.label ?? "",
          })
        : ""
    );
  }
</script>

{#snippet edited()}
  <BuilderSettingRow
    label={at("theme_builder_scheme_edited")}
    hint={third ? "" : at("theme_builder_scheme_hint")}
  >
    <BuilderSegmented
      label={at("theme_builder_scheme_edited")}
      labelHidden
      value={variant}
      items={[
        { value: "dark", label: at("theme_builder_scheme_dark") },
        { value: "light", label: at("theme_builder_scheme_light") },
      ]}
      onchange={(value) => (variant = value as ThemeVariant)}
    />
  </BuilderSettingRow>
{/snippet}
{#snippet color(name: string, label: string)}
  <BuilderSettingRow
    {label}
    reset={(third || name in ADMIN_FALLBACKS) && own[name] !== undefined
      ? { label: third?.reset || at("theme_look_reset"), onclick: () => setToken(name, "") }
      : undefined}
  >
    <div data-token={name}>
      <ColorInput
        value={hex[name] || "#000000"}
        allowAlpha
        translate={at}
        ariaLabel={label}
        oninput={(event) => setToken(name, event.currentTarget.value)}
      />
    </div>
  </BuilderSettingRow>
{/snippet}

{#if third}
  {#if third.schemes.length > 1}
    <section class="cb-card" data-section="scheme">
      <h3>{at("theme_builder_scheme")}</h3>
      <div class="cb-card-body">{@render edited()}</div>
    </section>
  {/if}
{:else}
  <section class="cb-card" data-section="scheme">
    <h3>{at("theme_builder_scheme")}</h3>
    <div class="cb-card-body">
      <BuilderSettingRow
        label={at("theme_builder_schemes")}
        hint={at("theme_builder_schemes_hint")}
      >
        <BuilderSegmented
          label={at("theme_builder_schemes")}
          labelHidden
          value={only || "both"}
          items={[
            { value: "both", label: at("theme_builder_schemes_both") },
            { value: "dark", label: at("theme_builder_schemes_dark") },
            { value: "light", label: at("theme_builder_schemes_light") },
          ]}
          onchange={setSchemes}
        />
      </BuilderSettingRow>
      {#if only}
        <p class="cb-note" data-scheme-unused>
          {at(
            only === "dark"
              ? "theme_builder_schemes_unused_light"
              : "theme_builder_schemes_unused_dark"
          )}
        </p>
      {:else}
        {@render edited()}
      {/if}
    </div>
  </section>
  <section class="cb-card" data-section="palette">
    <h3>{at("theme_builder_palette")}</h3>
    <div class="cb-card-body">
      <BuilderOptionCards
        kind="palette"
        label={at("theme_builder_palette")}
        labelHidden
        value={chosenPalette}
        items={paletteItems}
        onchange={choosePalette}
      >
        {#snippet drawing(item)}
          {const palette = $derived(palettes.find((entry) => entry.id === item.value))}
          {const colors = $derived(palette?.tokens || ownColors)}
          <span class="theme-swatch" style:background={colors.bg} style:border-color={colors.border}
            ><i style:background={accentWith(withPalette(item.value))}></i><i
              style:background={colors.panel}
            ></i></span
          >
        {/snippet}
      </BuilderOptionCards>
    </div>
  </section>
{/if}
{#each Object.entries(COLOR_GROUPS) as [group, names] (group)}
  <section class="cb-card cb-rows" data-section={`colors-${group}`}>
    <h3>{at(`theme_builder_colors_${group as ColorGroup}`)}</h3>
    {#if group === "admin"}<div class="cb-card-body">
        <p class="cb-note">{at("theme_builder_colors_admin_hint")}</p>
      </div>{/if}
    {#each names as name (name)}
      {@render color(name, at(`theme_builder_token_${name}`))}
    {/each}
  </section>
{/each}
{#if third?.names.length}
  <section class="cb-card cb-rows" data-section="colors-css">
    <h3>{at("theme_look_css_colors")}</h3>
    {#each third.names as name (name)}
      {@render color(name, name)}
    {/each}
  </section>
{/if}

<style>
  .theme-swatch {
    display: flex;
    gap: 6px;
    align-items: flex-end;
    width: 100%;
    max-width: 120px;
    height: 56px;
    padding: 8px;
    box-sizing: border-box;
    border: 1px solid;
    border-radius: 10px;
  }
  .theme-swatch i {
    flex: 1;
    height: 18px;
    border-radius: 5px;
  }
</style>
