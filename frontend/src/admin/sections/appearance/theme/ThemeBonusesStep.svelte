<script lang="ts">
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import ThemeScreenComposer from "./ThemeScreenComposer.svelte";

  // «Bonuses»: the gifts, the activation codes and the friends — the core's card, the road
  // of friends or the invitation — with how the list of what a friend's purchase gives is
  // shown (token `referral_bonus_list`) under the referral block's view.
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

  // «Collapsed» is the core's own: choosing it leaves the setting out.
  const BONUS_LISTS = ["collapsed", "expanded", "list"] as const;
  const folded = $derived(keyValue(builder, "screens.cabinet.bonuses.folded") !== false);
</script>

<ThemeScreenComposer {at} {builder} screen="bonuses" {plugins} {pictures} {onchange} {ondevice}>
  {#snippet panel(type)}
    {#if type === "referrals"}
      <!-- «Collapse referral bonuses» of the shop before: the theme's now. -->
      <BuilderSettingRow
        label={at("theme_builder_bonuses_folded")}
        hint={at("theme_builder_bonuses_folded_hint")}
        checked={folded}
        onchange={(on) =>
          onchange(setKey(builder, "screens.cabinet.bonuses.folded", on ? undefined : false))}
      />
      <!-- Under the line of the terms the list is out of sight: its look shows without it. -->
      {#if !folded}
        <BuilderOptionCards
          kind="bonus-list"
          label={at("theme_builder_bonuses_list")}
          value={String(keyValue(builder, "screens.cabinet.bonuses.bonus_list") ?? "collapsed")}
          items={BONUS_LISTS.map((value) => ({
            value,
            label: at(`theme_builder_bonuses_list_${value}`),
            hint: at(`theme_builder_bonuses_list_${value}_hint`),
          }))}
          onchange={(value) =>
            onchange(
              setKey(
                builder,
                "screens.cabinet.bonuses.bonus_list",
                value === "collapsed" ? undefined : value
              )
            )}
        >
          {#snippet drawing(item)}
            <span class="theme-bonus-list" data-view={item.value}><i></i><i></i><i></i></span>
          {/snippet}
        </BuilderOptionCards>
      {/if}
    {/if}
  {/snippet}
</ThemeScreenComposer>

<style>
  /* The list of bonuses: rows as they are, folded, or unfolded under a heading. */
  .theme-bonus-list {
    display: grid;
    gap: 4px;
    width: 100%;
    max-width: 100px;
    padding: 8px 0;
  }
  .theme-bonus-list i {
    display: block;
    height: 9px;
    border-radius: 3px;
    background: color-mix(in srgb, var(--admin-text) 24%, transparent);
  }
  .theme-bonus-list[data-view="collapsed"] i:not(:first-child) {
    display: none;
  }
  .theme-bonus-list:not([data-view="list"]) i:first-child {
    border: 1px solid color-mix(in srgb, var(--admin-text) 40%, transparent);
    background: transparent;
  }
</style>
