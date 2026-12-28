<script lang="ts">
  import { lookStyleSheetHref } from "$lib/theme/looks";
  import type { ThemeView } from "$lib/webapp/themeView";
  import type { ShellTheme } from "./shellTheme.svelte";

  // The style sheets of the theme shown, for the shell's <svelte:head>, the weakest first.
  let {
    view,
    theme,
    version,
  }: {
    view: ThemeView;
    theme: ShellTheme;
    /** One for every look sheet of the build. */
    version: string;
  } = $props();
</script>

{#if view.shellThemeBaseCssHref}
  <link rel="stylesheet" href={view.shellThemeBaseCssHref} data-theme-base-css="" />
{/if}
{#if view.shellThemeCssHref}
  <link
    rel="stylesheet"
    href={view.shellThemeCssHref}
    data-theme-css={view.resolvedThemeKey}
    onload={theme.stylesheetLoaded}
  />
{/if}
{#if view.shellEffectSheet}
  <link
    rel="stylesheet"
    href={lookStyleSheetHref("effect-fall", version)}
    data-effect-css={view.shellEffectSheet}
  />
{/if}
{#each view.shellLookStyleSheets as look (look)}
  <link
    rel="stylesheet"
    href={lookStyleSheetHref(look, version)}
    data-look-css={look}
    onload={() => theme.sheetSettled(look)}
    onerror={() => theme.sheetSettled(look)}
  />
{/each}
