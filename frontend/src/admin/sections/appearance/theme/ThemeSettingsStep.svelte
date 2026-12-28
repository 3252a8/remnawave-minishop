<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import ThemeScreenComposer from "./ThemeScreenComposer.svelte";

  // «Settings»: the views of its groups. Only the profile and the activation codes may be hidden.
  let {
    at,
    builder,
    plugins = [],
    pictures,
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    plugins?: readonly CabinetPluginBlock[];
    pictures: CheckoutPictures;
    onchange: (next: ThemeBuilder) => void;
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();
</script>

<ThemeScreenComposer {at} {builder} screen="settings" {plugins} {pictures} {onchange} {ondevice}>
  {#snippet options()}
    <p class="cb-note">{at("theme_builder_settings_note")}</p>
  {/snippet}
</ThemeScreenComposer>
