<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import ThemeBonusesStep from "./ThemeBonusesStep.svelte";
  import ThemeDevicesStep from "./ThemeDevicesStep.svelte";
  import ThemeDialogsStep from "./ThemeDialogsStep.svelte";
  import ThemeHomeStep from "./ThemeHomeStep.svelte";
  import ThemePluginBlocks from "./ThemePluginBlocks.svelte";
  import type { CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import ThemeSettingsStep from "./ThemeSettingsStep.svelte";
  import ThemeSupportStep from "./ThemeSupportStep.svelte";

  // The cabinet's screens: the home screen, the list of devices, «Bonuses», «Support»,
  // «Settings» and the windows and notices — each a section of its own file. The menu:
  // ThemeNavStep.
  let {
    at,
    builder,
    baseLooks = {},
    pluginBlocks = null,
    pictures,
    section,
    setting = "",
    onchange,
    ondevice,
    onshow,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The base's own settings, by their name in `looks`. */
    baseLooks?: Record<string, string>;
    /** The blocks of plugins, or `null` until the list is known. */
    pluginBlocks?: readonly CabinetPluginBlock[] | null;
    /** The shop's media library, for the pictures of the hero and the blocks. */
    pictures: CheckoutPictures;
    /** The setting of the logo the editor was opened at: its row is open. */
    setting?: string;
    section: "home" | "devices" | "bonuses" | "support" | "settings" | "dialogs";
    /** `words`: what the step did besides the setting; it can be undone at once. */
    onchange: (next: ThemeBuilder, words?: string) => void;
    /** The preview turns to the device a setting is of. */
    ondevice?: (device: "phone" | "desktop") => void;
    /** A sample was asked for: the preview comes in sight where it is not beside. */
    onshow?: () => void;
  } = $props();
  const plugins = $derived(pluginBlocks ?? []);
</script>

{#if section === "home"}
  <ThemeHomeStep
    {at}
    {builder}
    {baseLooks}
    {plugins}
    {pictures}
    start={setting ? "logo" : null}
    {onchange}
    {ondevice}
  />
{:else if section === "devices"}
  <ThemeDevicesStep {at} {builder} {plugins} {pictures} {onchange} {ondevice} />
{:else if section === "bonuses"}
  <ThemeBonusesStep {at} {builder} {plugins} {pictures} {onchange} {ondevice} />
{:else if section === "settings"}
  <ThemeSettingsStep {at} {builder} {plugins} {pictures} {onchange} {ondevice} />
{:else if section === "support"}
  <ThemeSupportStep {at} {builder} {plugins} {pictures} {onchange} {ondevice} />
{:else}
  <ThemeDialogsStep {at} {builder} {baseLooks} {ondevice} {onshow} {onchange} />
{/if}
{#if pluginBlocks && section !== "dialogs"}
  <ThemePluginBlocks
    {at}
    {builder}
    blocks={pluginBlocks}
    screen={section === "bonuses" ? "invite" : section}
    {onchange}
  />
{/if}
