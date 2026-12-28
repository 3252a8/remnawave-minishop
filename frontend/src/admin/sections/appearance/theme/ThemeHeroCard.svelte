<script lang="ts">
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { offersPixels } from "$lib/admin/themeBackgroundEditor";
  import { draftHero, withHeroValue, withHeroView } from "$lib/admin/themeHeroEditor.svelte";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import { HERO_SIZES, HERO_STATES, HERO_VIEWS, type HeroView } from "$lib/theme/hero";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import ThemeMediaPicker from "./ThemeMediaPicker.svelte";

  // The hero block (lib/admin/themeHeroEditor.svelte.ts): its view and height, the own
  // picture with one for each state of the customer, and the state the preview shows.
  let {
    at,
    builder,
    pictures,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    pictures: CheckoutPictures;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const hero = $derived(draftHero(builder));
  // A look at another view and back: the owner's pictures are where they were.
  let kept: typeof hero = null;
  function setView(view: HeroView) {
    if (hero?.view === "own") kept = hero;
    onchange(withHeroView(builder, view, kept));
  }
  const views = $derived(
    HERO_VIEWS.map((value) => ({
      value,
      label: at(`theme_builder_hero_view_${value}`),
      hint: at(`theme_builder_hero_view_${value}_hint`),
    }))
  );
</script>

<!-- The settings of the hero block, open under its row of the order; the eye of the row
     shows and hides it (lib/admin/themeHomeEditor.ts). -->
<div class="theme-hero-panel" data-section="hero">
  {#if hero}
    <div class="cb-card-body">
      <BuilderOptionCards
        kind="hero"
        label={at("theme_builder_hero")}
        labelHidden
        value={hero.view || "glass"}
        items={views}
        onchange={(value) => setView(value as HeroView)}
      >
        {#snippet drawing(item)}
          <span class="theme-hero" data-hero={item.value}><i></i></span>
        {/snippet}
      </BuilderOptionCards>
    </div>
    <BuilderSettingRow label={at("theme_builder_hero_size")}>
      <BuilderSegmented
        label={at("theme_builder_hero_size")}
        labelHidden
        value={hero.size || "m"}
        items={HERO_SIZES.map((value) => ({
          value,
          label: at(`theme_builder_hero_size_${value}`),
        }))}
        onchange={(value) => onchange(withHeroValue(builder, "size", value === "m" ? "" : value))}
      />
    </BuilderSettingRow>
    {#if hero.view === "own"}
      <BuilderSettingRow label={at("theme_builder_hero_picture")} wide>
        <ThemeMediaPicker
          {at}
          label={at("theme_builder_hero_picture")}
          value={hero.picture || ""}
          none={at("theme_builder_media_none")}
          {pictures}
          kind="hero"
          onchange={(url) => onchange(withHeroValue(builder, "picture", url))}
        />
      </BuilderSettingRow>
      {#if offersPixels(hero.pixelated, [hero.picture, ...Object.values(hero.frames ?? {})])}
        <BuilderSettingRow
          label={at("theme_builder_pixelated")}
          hint={at("theme_builder_pixelated_hint")}
          checked={hero.pixelated === true}
          onchange={(on) => onchange(withHeroValue(builder, "pixelated", on || undefined))}
        />
      {/if}
      <div class="cb-card-body"><p class="cb-note">{at("theme_builder_hero_frames_hint")}</p></div>
      {#each HERO_STATES as state (state)}
        <BuilderSettingRow label={at(`theme_builder_hero_state_${state}`)} wide>
          <ThemeMediaPicker
            {at}
            label={at(`theme_builder_hero_state_${state}`)}
            value={hero.frames?.[state] || ""}
            none={at("theme_builder_hero_as_picture")}
            {pictures}
            kind="frame"
            onchange={(url) => onchange(withHeroValue(builder, `frames.${state}`, url))}
          />
        </BuilderSettingRow>
      {/each}
    {:else}
      <div class="cb-card-body"><p class="cb-note">{at("theme_builder_hero_frames_ready")}</p></div>
    {/if}
  {/if}
</div>

<style>
  .theme-hero-panel {
    display: grid;
    gap: 4px;
  }
  .theme-hero {
    display: grid;
    place-items: center;
    width: 88px;
    height: 52px;
    margin: 4px auto;
    border-radius: 9px;
    border: 1px solid var(--admin-border);
  }
  .theme-hero i {
    display: block;
    width: 26px;
    height: 26px;
  }
  .theme-hero[data-hero="glass"] {
    background: radial-gradient(
      ellipse at 50% 30%,
      color-mix(in srgb, var(--accent) 35%, transparent),
      transparent 70%
    );
  }
  .theme-hero[data-hero="glass"] i {
    border-radius: 50%;
    background: linear-gradient(
      145deg,
      color-mix(in srgb, #fff 70%, transparent),
      color-mix(in srgb, var(--accent) 50%, transparent)
    );
    box-shadow: 0 0 10px color-mix(in srgb, var(--accent) 40%, transparent);
  }
  .theme-hero[data-hero="picture"] i {
    width: 60px;
    height: 34px;
    border-radius: 6px;
    background: linear-gradient(160deg, #3a5a8c, #b0507a 60%, #e0a050);
  }
  .theme-hero[data-hero="own"] i {
    border: 1.5px dashed color-mix(in srgb, var(--admin-text) 45%, transparent);
    border-radius: 6px;
  }
</style>
