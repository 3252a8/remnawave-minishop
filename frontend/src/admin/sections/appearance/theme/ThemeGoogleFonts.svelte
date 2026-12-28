<script lang="ts">
  import { googleMonoFontStack, googleSansFontStack } from "$lib/admin/appearanceOptions";
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { firstFontFamily } from "$lib/webapp/themeStyle";
  import type { Translate } from "$lib/webapp/types";
  import { Input } from "$components/ui/index.js";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";

  // A font of Google Fonts of the theme's own, by its family's name: the interface,
  // the logo and the numbers. The Mini App loads it from Google as the core's fonts
  // (themeStyle.ts googleFontsHrefForTheme); the token is the whole theme's.
  let {
    at,
    builder,
    third,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** A theme of somebody else's: the fonts it has itself and the way back to them. */
    third?: { tokens: Record<string, unknown>; reset: string };
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const FONTS = [
    { token: "font_sans", stack: googleSansFontStack },
    { token: "font_logo", stack: googleSansFontStack },
    { token: "font_mono", stack: googleMonoFontStack },
  ] as const;
  // Names of Google Fonts: letters, digits and spaces.
  const FAMILY = /^[A-Za-z0-9][A-Za-z0-9 ]{0,59}$/;
  let wrong = $state<Record<string, boolean>>({});

  const familyOf = (token: string) =>
    firstFontFamily(keyValue(builder, `style.tokens.${token}`) ?? "");
  function commit(font: (typeof FONTS)[number], text: string) {
    const family = text.trim().replace(/\s+/g, " ");
    wrong = { ...wrong, [font.token]: Boolean(family) && !FAMILY.test(family) };
    if (wrong[font.token] || family === familyOf(font.token)) return;
    onchange(
      setKey(builder, `style.tokens.${font.token}`, family ? font.stack(family) : undefined)
    );
  }
</script>

<section class="cb-card cb-rows" data-section="type-google">
  <h3>{at("theme_builder_google_fonts")}</h3>
  {#each FONTS as font (font.token)}
    <BuilderSettingRow
      label={at(`theme_builder_google_${font.token}`)}
      hint={third && font.token === "font_sans"
        ? ""
        : at(`theme_builder_google_${font.token}_hint`)}
      reset={third && familyOf(font.token)
        ? { label: third.reset, onclick: () => commit(font, "") }
        : undefined}
    >
      <Input
        value={familyOf(font.token)}
        placeholder={firstFontFamily(third?.tokens[font.token]) ||
          at("theme_builder_google_placeholder")}
        aria-label={at(`theme_builder_google_${font.token}`)}
        aria-invalid={wrong[font.token] || undefined}
        data-google-font={font.token}
        onchange={(event) => commit(font, event.currentTarget.value)}
      />
    </BuilderSettingRow>
    {#if wrong[font.token]}<p class="cb-note" role="alert">
        {at("theme_builder_google_wrong")}
      </p>{/if}
  {/each}
  <p class="cb-note cb-card-body">
    {at(third ? "theme_look_fonts_hint" : "theme_builder_google_hint")}
  </p>
</section>
