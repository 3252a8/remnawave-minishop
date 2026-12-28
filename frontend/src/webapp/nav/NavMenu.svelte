<script lang="ts">
  import { previewNav } from "$lib/webapp/builderPreview.svelte";
  import type { NavEntry } from "$lib/webapp/navItems";
  import NavBack from "./NavBack.svelte";
  import NavBar from "./NavBar.svelte";
  import NavFab from "./NavFab.svelte";
  import NavSegmented from "./NavSegmented.svelte";
  import NavSheet from "./NavSheet.svelte";
  import NavTopbar from "./NavTopbar.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type Action = () => void;

  // The cabinet's menu in the format drawn now (lib/theme/nav.ts, the shell picks the
  // phone's or the computer's). The core's own bar (NavBar) also draws the bar along
  // the edge, the tabs on top and the column at the side by the theme's attributes
  // (styles/theme-nav.css); the other formats have their own components.
  let {
    entries,
    format,
    screen = "home",
    brand = {},
    brandTitle = "",
    isAdmin = false,
    onAdmin = () => {},
    onHome = () => {},
    onPartner = () => {},
    partnerSettingsVisible = false,
    onNotifications = () => {},
    onPaymentHistory = () => {},
    onSecurity = () => {},
    t = (key) => key,
  }: {
    entries: readonly NavEntry[];
    format: string;
    screen?: string;
    brand?: Record<string, unknown>;
    brandTitle?: string;
    isAdmin?: boolean;
    onAdmin?: Action;
    onHome?: Action;
    onPartner?: Action;
    partnerSettingsVisible?: boolean;
    onNotifications?: Action;
    onPaymentHistory?: Action;
    onSecurity?: Action;
    t?: Translate;
  } = $props();

  let open = $state(false);
  // A new screen or another format closes an open sheet or fan.
  $effect(() => {
    void screen;
    void format;
    open = false;
  });
  // The theme editor's preview opens it to show it («Open the menu»).
  $effect(() => {
    open = previewNav.open;
  });
</script>

{#if format === "sheet"}
  <NavSheet {entries} {isAdmin} {onAdmin} bind:open {t} />
{:else if format === "fab"}
  <NavFab {entries} bind:open {t} />
{:else if format === "seg"}
  <NavSegmented {entries} {t} />
{:else if format === "topbar"}
  <NavTopbar {entries} {brand} {brandTitle} {isAdmin} {onAdmin} {t} />
{:else if format === "launcher"}
  {#if screen !== "home"}<NavBack {onHome} {t} />{/if}
{:else}
  <NavBar
    {entries}
    {brand}
    {brandTitle}
    {isAdmin}
    {onAdmin}
    {partnerSettingsVisible}
    {screen}
    {onNotifications}
    {onPartner}
    {onPaymentHistory}
    {onSecurity}
    {t}
  />
{/if}
