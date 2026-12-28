<script lang="ts">
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import { ColorInput, DateInput } from "$components/ui/index.js";
  import { Plus, Trash2 } from "$components/ui/icons.js";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    BACKGROUND_KINDS,
    KIND_MOTIONS,
    KIND_NUMBERS,
    kindMotion,
    kindNumber,
    KIND_PLACES,
    addedEffect,
    changedEffect,
    dateOfDay,
    dayOfDate,
    draftBackground,
    draftEffects,
    draftFigures,
    numberStops,
    offersPixels,
    offersTiles,
    removedEffect,
    withDesign,
    withFigure,
    chosenBackground,
    withKind,
    withParam,
    withTint,
    type AppearanceEvent,
    type BackgroundNumber,
    type BackgroundPlaceParam,
  } from "$lib/admin/themeBackgroundEditor";
  import { setKey } from "$lib/builder/edits";
  import { BACKGROUND_DESIGNS, grainOf } from "$lib/theme/background";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import {
    EFFECTS_DRAWN,
    FALL_AMOUNTS,
    FALL_LAYERS,
    FALL_SHAPES,
    type BuilderEffect,
  } from "$lib/theme/effects";
  import { THEME_SHELL_SETTINGS, type BgDesign, type LookBackground } from "$lib/theme/looks";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import { BACKGROUND_FIGURES } from "$lib/appearance/art/themeArt";
  import ThemeMediaPicker from "./ThemeMediaPicker.svelte";

  // «Background and effects»: what lies behind the screens — its kind, numbers, places
  // and pictures — and the effects over it with their time (lib/admin/themeBackgroundEditor.ts).
  let {
    at,
    builder,
    baseLooks = {},
    pictures,
    events = [],
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    baseLooks?: Record<string, string>;
    pictures: CheckoutPictures;
    /** The events plugins offer for the time of an effect. */
    events?: readonly AppearanceEvent[];
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const background = $derived(draftBackground(builder, baseLooks.background ?? ""));
  const kind = $derived<LookBackground>(background.kind || "plain");
  /** Windows 95 has a wallpaper on the home screen, which is none of the kinds. */
  const baseKind = $derived(
    baseLooks.background ?? (baseLooks.surface === "win95" ? "wallpaper" : "")
  );
  // A look at another kind and back: the pictures and the numbers are where they were.
  const left: Partial<Record<LookBackground, typeof background>> = {};
  function setKind(next: LookBackground) {
    left[kind] = background;
    onchange(chosenBackground(builder, next, left[next], baseKind));
  }
  const kinds = $derived(
    BACKGROUND_KINDS.map((value) => ({
      value,
      label: at(`theme_builder_background_${value}`),
      hint: at(`theme_builder_background_${value}_hint`),
    }))
  );
  // Tiles start at the top left: they have a width and no position.
  const tiled = $derived(kind === "media" && background.params?.fit === "tile");
  const numbers = $derived(
    (Object.entries(KIND_NUMBERS[kind]) as [BackgroundNumber, number][]).filter(
      ([name]) =>
        name !== "speed" && (name !== "tile" || tiled) && (name !== "scale" || design === "figures")
    )
  );
  // A value stored outside the kind's bounds shows (and draws) as the nearest bound.
  const numberOf = (name: BackgroundNumber, fallback: number) =>
    String(kindNumber(kind, name, background.params?.[name] ?? fallback));
  const placeOf = (name: BackgroundPlaceParam) =>
    name === "motion"
      ? kindMotion(kind, background.params?.motion)
      : String(background.params?.[name] ?? THEME_SHELL_SETTINGS[`bg_${name}`].default);
  const MEDIA = ["dark", "light", "phone"] as const;
  const chosen = $derived(MEDIA.map((name) => background.media?.[name]));
  const placeItems = (name: BackgroundPlaceParam) =>
    (name === "motion"
      ? (KIND_MOTIONS[kind] ?? [])
      : Object.keys(THEME_SHELL_SETTINGS[`bg_${name}`].values)
    )
      .filter((value) => value !== "tile" || offersTiles(background.params?.fit, chosen))
      .map((value) => ({
        value,
        label: at(`theme_builder_background_${name}_${value}`),
      }));
  // The drawing of a kind, as cards; the place is the soft light's only.
  const design = $derived<BgDesign>(
    background.params?.design ?? BACKGROUND_DESIGNS[kind]?.[0] ?? "soft"
  );
  // Another light and back: the soft one comes from where it did.
  let leftPlace: string | undefined;
  // The figures of the media library too, and so are they when another drawing was looked at.
  const figures = $derived(design === "figures" ? draftFigures(builder) : []);
  const ownTint = $derived(design === "figures" && background.params?.tint === "own");
  const colors = $derived(ownTint ? [] : (["color_from", "color_to"] as const));
  let leftFigures: string[] = [];
  function setDesign(value: BgDesign) {
    if (figures.length) leftFigures = figures;
    if (value === "figures") return onchange(withDesign(builder, value, leftFigures));
    if (kind === "light" && design === "soft") leftPlace = background.params?.place;
    const next = withDesign(builder, value);
    onchange(
      kind === "light" && value === "soft" && leftPlace ? withParam(next, "place", leftPlace) : next
    );
  }
  const designs = $derived(
    (BACKGROUND_DESIGNS[kind] ?? []).map((value) => ({
      value,
      label: at(`theme_builder_background_design_${kind}_${value}`),
      hint: at(`theme_builder_background_design_${kind}_${value}_hint`),
    }))
  );
  const places = $derived(
    KIND_PLACES[kind].filter(
      (name) => (name !== "place" || design === "soft") && (name !== "position" || !tiled)
    )
  );
  // The pace of the motion, offered while there is one.
  const speed = $derived(
    kind in KIND_NUMBERS && "speed" in KIND_NUMBERS[kind] && placeOf("motion") !== "none"
      ? (KIND_NUMBERS[kind].speed as number)
      : null
  );
  const setMedia = (scheme: (typeof MEDIA)[number]) => (url: string) =>
    onchange(setKey(withKind(builder, "media"), `style.background.media.${scheme}`, url));

  const effects = $derived(draftEffects(builder));
  const WHEN = ["always", "dates", "event"] as const;
  const whenOf = (effect: BuilderEffect) =>
    effect.when?.startsWith("event:") ? "event" : effect.when || "always";
  function setWhen(index: number, value: string) {
    const event = events[0] ? `event:${events[0].id}` : "";
    if (value === "event" && !event) return;
    changeEffect(index, { when: value === "event" ? event : value });
  }
  const changeEffect = (index: number, change: Partial<BuilderEffect>) =>
    onchange(changedEffect(builder, index, change));
  const setParam = (index: number, effect: BuilderEffect, name: string, value?: string) => {
    const params = { ...effect.params, [name]: value };
    if (value === undefined) delete params[name as keyof typeof params];
    // The garland has the top edge to itself: under and over the blocks are one place.
    if (params.shape === "garland") delete params.layer;
    changeEffect(index, { params });
  };
  const EFFECT_PARAMS = [
    ["amount", FALL_AMOUNTS, "few"],
    ["layer", FALL_LAYERS, "behind"],
  ] as const;
  const shapes = (effect: BuilderEffect) =>
    FALL_SHAPES.filter((shape) => shape !== "event" || whenOf(effect) === "event").map((value) => ({
      value,
      label: at(`theme_builder_effect_shape_${value}`),
    }));
</script>

<section class="cb-card" data-section="background">
  <h3>{at("theme_builder_background")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="background"
      label={at("theme_builder_background")}
      labelHidden
      value={draftBackground(builder, baseKind).kind ?? kind}
      items={kinds}
      onchange={(value) => setKind(value as LookBackground)}
    >
      {#snippet drawing(item)}
        <span class="theme-bg" data-bg={item.value}></span>
      {/snippet}
    </BuilderOptionCards>
  </div>
  {#if designs.length}
    <div class="cb-card-body" data-section="background-design">
      <BuilderOptionCards
        kind="background-design"
        label={at("theme_builder_background_design")}
        value={design}
        items={designs}
        onchange={(value) => setDesign(value as BgDesign)}
      >
        {#snippet drawing(item)}
          <span class="theme-bg" data-bg={kind} data-design={item.value}></span>
        {/snippet}
      </BuilderOptionCards>
    </div>
  {/if}
  {#if design === "figures"}
    {#each figures.length < BACKGROUND_FIGURES ? [...figures, ""] : figures as figure, index (index)}
      {const label = $derived(at(`theme_builder_background_figure_${index + 1}`))}
      <BuilderSettingRow {label} wide>
        <ThemeMediaPicker
          {at}
          {label}
          value={figure}
          none={at("theme_builder_background_figure_none")}
          {pictures}
          kind="figure"
          onchange={(name) => onchange(withFigure(builder, index, name))}
        />
      </BuilderSettingRow>
    {/each}
    <BuilderSettingRow
      label={at("theme_builder_background_tint")}
      hint={at("theme_builder_background_tint_hint")}
      checked={ownTint}
      onchange={(own) => onchange(withTint(builder, own))}
    />
  {/if}
  {#each numbers as [name, fallback] (name)}
    <BuilderSettingRow label={at(`theme_builder_background_${name}`)}>
      <BuilderStepSlider
        label={at(`theme_builder_background_${name}`)}
        value={numberOf(name, fallback)}
        items={numberStops(kind, name, numberOf(name, fallback))}
        onchange={(value) => onchange(withParam(builder, name, Number(value)))}
      />
    </BuilderSettingRow>
  {/each}
  {#each places as name (name)}
    <BuilderSettingRow
      label={at(`theme_builder_background_${name}`)}
      hint={name === "position" ? at("theme_builder_background_position_hint") : undefined}
    >
      <BuilderSegmented
        label={at(`theme_builder_background_${name}`)}
        labelHidden
        value={placeOf(name)}
        items={placeItems(name)}
        onchange={(value) =>
          onchange(
            withParam(
              builder,
              name,
              value === THEME_SHELL_SETTINGS[`bg_${name}`].default ? undefined : value
            )
          )}
      />
    </BuilderSettingRow>
  {/each}
  {#if speed !== null}
    <BuilderSettingRow
      label={at("theme_builder_background_speed")}
      hint={at("theme_builder_background_speed_hint")}
    >
      <BuilderStepSlider
        label={at("theme_builder_background_speed")}
        value={numberOf("speed", speed)}
        items={numberStops(kind, "speed", numberOf("speed", speed))}
        onchange={(value) => onchange(withParam(builder, "speed", Number(value)))}
      />
    </BuilderSettingRow>
  {/if}
  {#if kind === "shapes"}
    {#each colors as name (name)}
      {const color = $derived(background.params?.[name] ?? "")}
      <BuilderSettingRow
        label={at(`theme_builder_background_${name}`)}
        hint={at("theme_builder_background_color_hint")}
      >
        <span class="theme-bg-color">
          {#if color}
            <AdminButton
              size="sm"
              variant="ghost"
              data-color-reset={name}
              onclick={() => onchange(withParam(builder, name, undefined))}
              >{at("theme_builder_background_color_reset")}</AdminButton
            >
          {/if}
          <ColorInput
            value={color}
            translate={at}
            ariaLabel={at(`theme_builder_background_${name}`)}
            oninput={(event) =>
              /^#[0-9a-fA-F]{6}$/.test(event.currentTarget.value) &&
              onchange(withParam(builder, name, event.currentTarget.value.toLowerCase()))}
          />
        </span>
      </BuilderSettingRow>
    {/each}
    <BuilderSettingRow
      label={at("theme_builder_background_grain")}
      hint={at("theme_builder_background_grain_hint")}
    >
      <BuilderSegmented
        label={at("theme_builder_background_grain")}
        labelHidden
        value={grainOf(background.params || {}) || "fine"}
        items={(["none", "fine", "medium", "strong"] as const).map((value) => ({
          value,
          label: at(`theme_builder_background_grain_${value}`),
        }))}
        onchange={(value) =>
          onchange(withParam(builder, "grain", value === "fine" ? undefined : value))}
      />
    </BuilderSettingRow>
  {/if}
  {#if kind === "media"}
    {#if offersPixels(background.params?.pixelated, chosen)}
      <BuilderSettingRow
        label={at("theme_builder_pixelated")}
        hint={at("theme_builder_pixelated_hint")}
        checked={background.params?.pixelated === true}
        onchange={(on) => onchange(withParam(builder, "pixelated", on || undefined))}
      />
    {/if}
    {#each MEDIA as scheme (scheme)}
      <BuilderSettingRow
        label={at(`theme_builder_background_media_${scheme}`)}
        hint={at(`theme_builder_background_media_${scheme}_hint`)}
        wide
      >
        <ThemeMediaPicker
          {at}
          label={at(`theme_builder_background_media_${scheme}`)}
          value={background.media?.[scheme] || ""}
          none={at(scheme === "dark" ? "theme_builder_media_none" : "theme_builder_media_as_dark")}
          {pictures}
          onchange={setMedia(scheme)}
        />
      </BuilderSettingRow>
    {/each}
  {/if}
</section>

<section class="cb-card" data-section="effects">
  <h3>{at("theme_builder_effects")}</h3>
  <div class="cb-card-body"><p class="cb-note">{at("theme_builder_effects_hint")}</p></div>
  {#each effects as effect, index (index)}
    <div class="theme-effect" data-effect={index}>
      <div class="theme-effect-head">
        <h4>{at("theme_builder_effect_title", { number: index + 1 })}</h4>
        <AdminButton
          size="sm"
          variant="ghost"
          aria-label={at("theme_builder_effect_remove", { number: index + 1 })}
          onclick={() => onchange(removedEffect(builder, index))}
          ><Trash2 size={15} aria-hidden="true" /></AdminButton
        >
      </div>
      <BuilderSettingRow label={at("theme_builder_effect_shape")} wide>
        <BuilderSegmented
          label={at("theme_builder_effect_shape")}
          labelHidden
          value={effect.params?.shape || "snow"}
          items={shapes(effect)}
          onchange={(value) => setParam(index, effect, "shape", value)}
        />
      </BuilderSettingRow>
      {#each EFFECT_PARAMS.filter(([name]) => name !== "layer" || effect.params?.shape !== "garland") as [name, values, fallback] (name)}
        <BuilderSettingRow label={at(`theme_builder_effect_${name}`)}>
          <BuilderSegmented
            label={at(`theme_builder_effect_${name}`)}
            labelHidden
            value={effect.params?.[name] || fallback}
            items={values.map((value) => ({
              value,
              label: at(`theme_builder_effect_${name}_${value}`),
            }))}
            onchange={(value) =>
              setParam(index, effect, name, value === fallback ? undefined : value)}
          />
        </BuilderSettingRow>
      {/each}
      <BuilderSettingRow label={at("theme_builder_effect_when")} wide>
        <BuilderSegmented
          label={at("theme_builder_effect_when")}
          labelHidden
          value={whenOf(effect)}
          items={WHEN.filter((value) => value !== "event" || events.length).map((value) => ({
            value,
            label: at(`theme_builder_effect_when_${value}`),
          }))}
          onchange={(value) => setWhen(index, value)}
        />
      </BuilderSettingRow>
      {#if whenOf(effect) === "dates" && effect.dates}
        {const dates = $derived(effect.dates)}
        <div class="theme-effect-dates">
          {#each [["from", dates.from], ["to", dates.to]] as const as [end, day] (end)}
            <label class="theme-effect-date">
              <span>{at(`theme_builder_effect_${end}`)}</span>
              <DateInput
                value={dateOfDay(day)}
                ariaLabel={at(`theme_builder_effect_${end}`)}
                onValueChange={(value: string) => {
                  const next = dayOfDate(value);
                  if (next) changeEffect(index, { dates: { ...dates, [end]: next } });
                }}
              />
            </label>
          {/each}
        </div>
        <div class="cb-card-body">
          <p class="cb-note">{at("theme_builder_effect_dates_hint")}</p>
        </div>
      {:else if whenOf(effect) === "event"}
        <BuilderSettingRow label={at("theme_builder_effect_event")}>
          <AdminSelect
            ariaLabel={at("theme_builder_effect_event")}
            value={(effect.when || "").slice("event:".length)}
            items={events.map((event) => ({
              value: event.id,
              label: `${event.plugin}: ${event.label}`,
            }))}
            onValueChange={(value: string) => changeEffect(index, { when: `event:${value}` })}
          />
        </BuilderSettingRow>
      {/if}
    </div>
  {/each}
  {#if effects.length < EFFECTS_DRAWN}
    <div class="cb-card-body">
      <AdminButton size="sm" data-effect-add onclick={() => onchange(addedEffect(builder))}
        ><Plus size={15} aria-hidden="true" />{at("theme_builder_effect_add")}</AdminButton
      >
    </div>
  {/if}
</section>

<style>
  .theme-bg {
    display: block;
    width: 100%;
    max-width: 120px;
    height: 56px;
    border-radius: 9px;
    border: 1px solid var(--admin-border);
    background-color: var(--admin-bg);
  }
  .theme-bg[data-bg="dots"] {
    background-image: radial-gradient(
      circle,
      color-mix(in srgb, var(--admin-text) 30%, transparent) 1px,
      transparent 1.6px
    );
    background-size: 9px 9px;
  }
  .theme-bg[data-bg="grid"] {
    background-image:
      linear-gradient(color-mix(in srgb, var(--admin-text) 22%, transparent) 1px, transparent 1px),
      linear-gradient(
        90deg,
        color-mix(in srgb, var(--admin-text) 22%, transparent) 1px,
        transparent 1px
      );
    background-size: 12px 12px;
  }
  /* The lights as their drawings draw them (styles/theme-background.css): soft glows that
     go out slowly; a card of a kind shows its soft drawing. */
  .theme-bg[data-bg="light"] {
    background-image:
      radial-gradient(
        ellipse 80% 70% at 22% -6%,
        color-mix(in srgb, var(--accent) 55%, transparent),
        color-mix(in srgb, var(--accent) 22%, transparent) 40%,
        transparent 75%
      ),
      radial-gradient(
        ellipse 70% 60% at 90% 6%,
        color-mix(in srgb, color-mix(in srgb, var(--accent) 60%, #4aa3ff) 40%, transparent),
        transparent 72%
      ),
      radial-gradient(
        ellipse 90% 40% at 50% 110%,
        color-mix(in srgb, var(--accent) 22%, transparent),
        transparent 75%
      );
  }
  .theme-bg[data-bg="light"][data-design="rays"] {
    background-image:
      conic-gradient(
        from 150deg at 50% -30%,
        transparent 2deg,
        color-mix(in srgb, var(--accent) 16%, transparent) 10deg,
        transparent 18deg 22deg,
        color-mix(in srgb, var(--accent) 16%, transparent) 30deg,
        transparent 38deg 44deg,
        color-mix(in srgb, var(--accent) 16%, transparent) 52deg,
        transparent 60deg
      ),
      radial-gradient(
        ellipse 85% 70% at 50% -12%,
        color-mix(in srgb, var(--accent) 50%, transparent),
        transparent 75%
      );
  }
  .theme-bg[data-bg="light"][data-design="horizon"] {
    background-image:
      radial-gradient(
        ellipse 120% 40% at 50% -8%,
        color-mix(in srgb, var(--accent) 55%, transparent),
        transparent 78%
      ),
      radial-gradient(
        ellipse 110% 50% at 50% 112%,
        color-mix(in srgb, var(--accent) 40%, transparent),
        transparent 78%
      );
  }
  /* A lit stage is dark in either scheme of the admin. */
  .theme-bg[data-bg="scene"] {
    background-color: #14171d;
    background-image:
      radial-gradient(
        ellipse 70% 60% at 50% 14%,
        color-mix(in srgb, color-mix(in srgb, var(--accent) 35%, #fff) 34%, transparent),
        transparent 75%
      ),
      radial-gradient(
        ellipse 95% 34% at 50% 104%,
        color-mix(in srgb, var(--accent) 40%, transparent),
        transparent 78%
      ),
      linear-gradient(#08090c, #14171d 70%);
  }
  .theme-bg[data-bg="tariff"] {
    background-image:
      radial-gradient(
        ellipse 80% 64% at 50% 10%,
        color-mix(in srgb, #e5487a 52%, transparent),
        color-mix(in srgb, #e5487a 18%, transparent) 45%,
        transparent 76%
      ),
      radial-gradient(
        ellipse 130% 100% at 50% 0%,
        color-mix(in srgb, #e5487a 18%, transparent),
        transparent 80%
      );
  }
  .theme-bg[data-bg="tariff"][data-design="duo"] {
    background-image:
      radial-gradient(
        ellipse 80% 70% at 22% -4%,
        color-mix(in srgb, #e5487a 52%, transparent),
        transparent 75%
      ),
      radial-gradient(
        ellipse 70% 60% at 88% 18%,
        color-mix(in srgb, var(--accent) 34%, transparent),
        transparent 75%
      );
  }
  /* The renders themselves, in the colours the theme gives them. */
  .theme-bg[data-bg="shapes"] {
    --form: url("/checkout-art/shapes/spheres-light.webp?v=1") center 46% / 92px no-repeat;
    position: relative;
    overflow: hidden;
  }
  .theme-bg[data-bg="shapes"][data-design="rings"] {
    --form: url("/checkout-art/shapes/rings-light.webp?v=1") center 46% / 88px no-repeat;
  }
  .theme-bg[data-bg="shapes"][data-design="ribbons"] {
    --form: url("/checkout-art/shapes/ribbons-light.webp?v=1") center 42% / 124px no-repeat;
  }
  .theme-bg[data-bg="shapes"][data-design="figures"] {
    --form:
      url("/checkout-art/glass/shield-small.webp?v=1") 96% 130% / 62px no-repeat,
      url("/checkout-art/glass/globe-small.webp?v=1") 6% 108% / 34px no-repeat,
      url("/checkout-art/glass/spark-small.webp?v=1") 26% 12% / 17px no-repeat;
  }
  .theme-bg[data-bg="shapes"]::before {
    content: "";
    position: absolute;
    inset: 0;
    background:
      var(--form),
      linear-gradient(
        150deg,
        color-mix(in srgb, var(--accent) 88%, white) 20%,
        color-mix(in oklch, var(--accent), #c04dff) 80%
      );
    background-blend-mode: hard-light;
    mask: var(--form);
  }
  .theme-bg[data-bg="shapes"][data-design="figures"]::before {
    background-blend-mode: luminosity;
  }
  .theme-bg-color {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .theme-bg[data-bg="media"] {
    background-image: linear-gradient(160deg, #3a5a8c, #b0507a 60%, #e0a050);
  }
  .theme-effect {
    display: grid;
    gap: 4px;
    padding: 8px 0;
    border-top: 1px solid var(--admin-border);
  }
  .theme-effect-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 16px;
  }
  .theme-effect-head h4 {
    margin: 0;
    font-size: 14px;
  }
  .theme-effect-dates {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    padding: 4px 16px;
  }
  .theme-effect-date {
    display: grid;
    gap: 4px;
    font-size: 13px;
    color: var(--admin-muted);
  }
</style>
