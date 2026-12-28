<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import ThemeScreenComposer from "./ThemeScreenComposer.svelte";

  // «Support»: the way to write, the requests — as tabs or columns by their state — the
  // conversation as a block, opened after the screen is drawn, and the shop's help. The
  // topics and the articles are the owner's documents: the note says where they are and
  // that a help without them is not on the screen.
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

<ThemeScreenComposer {at} {builder} screen="support" {plugins} {pictures} {onchange} {ondevice}>
  {#snippet options()}
    <p class="cb-note">{at("theme_builder_support_note")}</p>
  {/snippet}
</ThemeScreenComposer>
