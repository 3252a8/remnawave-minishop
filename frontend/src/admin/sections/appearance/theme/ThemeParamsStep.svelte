<script lang="ts">
  import { ColorInput } from "$components/ui/index.js";
  import { againstBase, baseForm } from "$lib/admin/themeEditor";
  import type { ThemeEntry, ThemeVariant } from "$lib/admin/appearanceOptions";
  import { faintShadow } from "$lib/admin/themeShadow";
  import { keyValue, setKey } from "$lib/builder/edits";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import {
    BUILDER_PILL_ROUND,
    BUILDER_RADIUS_LIMIT,
    SHADOW_ALPHA_RANGE,
    SHADOW_BLUR_RANGE,
    SHADOW_DEFAULTS,
    SHADOW_X_RANGE,
    SHADOW_Y_RANGE,
    isIconFileUrl,
    type BuilderRadius,
  } from "$lib/theme/style";
  import {
    BORDER_WIDTH_RANGE,
    BUTTON_HEIGHT_RANGE,
    ICON_SIZE_RANGE,
    ICON_STROKE_RANGE,
    MATERIAL_BLUR_RANGE,
    MATERIAL_FILL_RANGE,
    PROGRESS_HEIGHT_RANGE,
    SUB_EXPIRING_HOURS,
    ICON_SET_NAMES,
    THEME_STYLE_SETTINGS,
    TRAFFIC_LOW_RANGE,
    type ThemeStyleSettingName,
  } from "$lib/theme/styleSettings";
  import type { Translate } from "$lib/webapp/types";
  import {
    FLOATING_SHADOWS,
    FLOATING_SHADOW_TOKENS,
    floatingShadow,
    floatingShadowValue,
  } from "$lib/admin/themeSurfaceShadows";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";
  import ThemeIconRow from "./ThemeIconRow.svelte";
  import { CORE_NAV_ICONS } from "$lib/webapp/navItems";

  // The style by parameters (lib/theme/style.ts): «Form and shadows», «Surfaces»,
  // «Buttons», «Bars» and «Icons». Every value is exact; what a section does not set
  // is the base's. A base that draws a whole look of its own (Windows 95, ASCII) shows
  // no choice as its own; what is chosen here is drawn over it.
  let {
    at,
    builder,
    base,
    variant,
    baseLooks = {},
    section,
    pictures,
    onbackground,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The entry of the built-in base and the scheme being edited: what a shadow falls on. */
    base: ThemeEntry | undefined;
    variant: ThemeVariant;
    /** The base's own settings, by their name in `looks`. */
    baseLooks?: Record<string, string>;
    section: "shape" | "surface" | "buttons" | "progress" | "icons";
    /** The media library: the own icons of the menu. */
    pictures: CheckoutPictures;
    /** Opens «Background and effects»: glass brings a background of its own. */
    onbackground: () => void;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const wholeBase = $derived(Boolean(baseLooks.surface && baseLooks.surface !== "plain"));
  /** What a slider stands on while the theme sets no number: the base's own. */
  const form = $derived(baseForm(baseLooks.surface));
  /** What the base draws for a setting: its own value, none for a whole look, or the core's. */
  const baseOf = (name: ThemeStyleSettingName) =>
    baseLooks[name] ?? (wholeBase ? "" : THEME_STYLE_SETTINGS[name].default);
  const choiceOf = (path: string, name: ThemeStyleSettingName) =>
    String(keyValue(builder, path) ?? baseOf(name));
  const set = (path: string, value: unknown) => onchange(setKey(builder, path, value));
  const setChoice = (path: string, name: ThemeStyleSettingName) => (value: string) =>
    set(path, againstBase(value, baseOf(name)));

  const options = (name: ThemeStyleSettingName, prefix: string, hints = false) =>
    Object.keys(THEME_STYLE_SETTINGS[name].values).map((value) => ({
      value,
      label: at(`${prefix}_${value}`),
      ...(hints ? { hint: at(`${prefix}_${value}_hint`) } : {}),
    }));
  /**
   * The stops of a slider: a scale the row can show (labels without units, the row
   * names them), with the value the theme has and the one it starts from when they lie
   * between them.
   */
  const steps = (
    [from, to, step]: readonly [number, number, number],
    ...more: (number | undefined)[]
  ) => {
    const values: number[] = more.filter((value) => value !== undefined);
    for (
      let tenth = Math.round(from * 10);
      tenth <= Math.round(to * 10);
      tenth += Math.round(step * 10)
    )
      values.push(tenth / 10);
    return [...new Set(values)]
      .sort((a, b) => a - b)
      .map((value) => ({ value: String(value), label: String(value) }));
  };
  /** A number of the draft, or the one shown while it sets none. */
  const numberAt = (path: string, fallback: number) => {
    const value = keyValue(builder, path);
    return typeof value === "number" ? value : fallback;
  };
  const setNumber = (path: string, fallback: number) => (value: string) =>
    set(path, Number(value) === fallback ? undefined : Number(value));

  // Glass: its blur, how dense it is, and the background it brings while none is chosen.
  const material = $derived(choiceOf("style.material.kind", "material"));
  const GLASS_BLUR: Partial<Record<string, number>> = { glass: 28, crystal: 8 };
  const brought = $derived(
    keyValue(builder, "style.background.kind") === undefined && GLASS_BLUR[material] !== undefined
  );

  const buttonShadow = $derived.by(() => {
    const value = keyValue(builder, "style.buttons.shadow");
    return value === "card" ? "card" : value && typeof value === "object" ? "own" : "none";
  });

  // The light scheme of the core has a fill of its own, which is none of these.
  const buttonFill = $derived(
    variant === "light" && keyValue(builder, "style.buttons.fill") === undefined
      ? (baseLooks.button_fill ?? "")
      : choiceOf("style.buttons.fill", "button_fill")
  );
  /** The gradient chosen in the dark scheme is the base's own again: the light one keeps its fill. */
  function setButtonFill(value: string) {
    if (value === buttonFill) return;
    const base = variant === "dark" && value === baseOf("button_fill");
    set("style.buttons.fill", base ? undefined : value);
  }
  /** The theme gives the cards a shadow; without one they are as the base draws them. */
  const cardShadow = $derived(keyValue(builder, "style.shape.shadow") !== undefined);
  // A shadow switched off and on again is as the owner had made it.
  const left: Partial<Record<string, unknown>> = {};
  function setShadow(path: "style.shape.shadow" | "style.buttons.shadow", value: "card" | boolean) {
    const now = keyValue(builder, path);
    if (now && typeof now === "object") left[path] = now;
    const own = value === true ? (left[path] ?? { y: SHADOW_DEFAULTS.y }) : undefined;
    set(path, value === "card" ? value : own);
  }
  /** From half its height a button is round: the stops end before it. */
  const buttonRadiusEnd = $derived(
    Math.min(
      BUILDER_RADIUS_LIMIT,
      Math.ceil(numberAt("style.buttons.height", form.button) / 8 - 1) * 4
    )
  );

  // Corners: one number is every role at once; a change of one role writes
  // them all by roles.
  const ROLES = ["card", "control", "button", "tile"] as const;
  const radius = $derived(
    keyValue(builder, "style.shape.radius") as number | BuilderRadius | undefined
  );
  /** Without corners of their own the buttons and the tiles take those of the fields. */
  const cornersWithout = (role: keyof BuilderRadius, roles: BuilderRadius | undefined) =>
    role === "pill"
      ? form.pill
      : ((role === "button" || role === "tile" ? roles?.control : undefined) ?? form.radius);
  const roleRadius = (role: (typeof ROLES)[number]) =>
    typeof radius === "number" ? radius : (radius?.[role] ?? cornersWithout(role, radius));
  function setRole(role: keyof BuilderRadius, value: number) {
    const roles: BuilderRadius =
      typeof radius === "number"
        ? Object.fromEntries(ROLES.map((name) => [name, radius]))
        : { ...(radius || {}) };
    // What stands without a value of the role: a corner taken back leaves nothing.
    if (value === cornersWithout(role, roles)) delete roles[role];
    else roles[role] = value;
    set("style.shape.radius", Object.keys(roles).length ? roles : undefined);
  }
  const pill = $derived(typeof radius === "object" ? radius.pill : undefined);

  /** An own icon of a menu's item, or the core's again for "". */
  function setIcon(name: string, url: string) {
    const own = { ...((keyValue(builder, "style.icons.set") as Record<string, string>) || {}) };
    if (url) own[name] = url;
    else delete own[name];
    const next = setKey(builder, "style.icons.set", Object.keys(own).length ? own : undefined);
    // Without a picture of the library there is nothing the choice of the colour is about.
    const pictured = Object.values(own).some(isIconFileUrl);
    onchange(pictured ? next : setKey(next, "style.icons.color", undefined));
  }
  const iconColor = $derived(String(keyValue(builder, "style.icons.color") ?? ""));
  const iconPictures = $derived(
    Object.values((keyValue(builder, "style.icons.set") as Record<string, string>) || {}).some(
      isIconFileUrl
    )
  );
</script>

{#snippet shadowRows(path: "style.shape.shadow" | "style.buttons.shadow")}
  {const color = $derived(String(keyValue(builder, `${path}.color`) ?? ""))}
  {const faint = $derived(faintShadow(builder, base, variant, path))}
  {const own = $derived(color.startsWith("#"))}
  {#each [["x", SHADOW_X_RANGE], ["y", SHADOW_Y_RANGE], ["blur", SHADOW_BLUR_RANGE], ["alpha", SHADOW_ALPHA_RANGE]] as const as [part, range] (part)}
    <BuilderSettingRow label={at(`theme_builder_shadow_${part}`)}>
      <BuilderStepSlider
        label={at(`theme_builder_shadow_${part}`)}
        value={String(numberAt(`${path}.${part}`, SHADOW_DEFAULTS[part]))}
        items={steps(
          [range[0], range[1], (range[1] - range[0]) / (part === "alpha" ? 10 : 8)],
          numberAt(`${path}.${part}`, SHADOW_DEFAULTS[part]),
          SHADOW_DEFAULTS[part]
        )}
        onchange={(value) => set(`${path}.${part}`, Number(value))}
      />
    </BuilderSettingRow>
  {/each}
  <BuilderSettingRow
    label={at("theme_builder_shadow_color")}
    hint={at("theme_builder_shadow_color_hint")}
    wide
  >
    <BuilderSegmented
      label={at("theme_builder_shadow_color")}
      labelHidden
      value={own ? "own" : color || SHADOW_DEFAULTS.color}
      items={["dark", "accent", "text", "own"].map((value) => ({
        value,
        label: at(`theme_builder_shadow_color_${value}`),
      }))}
      onchange={(value) => set(`${path}.color`, value === "own" ? "#000000" : value)}
    />
  </BuilderSettingRow>
  {#if own}
    <BuilderSettingRow label={at("theme_builder_shadow_color_own")}>
      <ColorInput
        value={color}
        translate={at}
        ariaLabel={at("theme_builder_shadow_color_own")}
        oninput={(event) =>
          /^#[0-9a-fA-F]{6}$/.test(event.currentTarget.value) &&
          set(`${path}.color`, event.currentTarget.value)}
      />
    </BuilderSettingRow>
  {/if}
  <!-- Under the choice of the colour: gone the moment another one is chosen. -->
  {#if faint}
    <div class="cb-card-body">
      <p class="cb-note" role="status" data-shadow-faint={faint}>
        {at(faint === "black" ? "theme_builder_shadow_faint" : "theme_builder_shadow_faint_own")}
      </p>
    </div>
  {/if}
{/snippet}

{#if section === "shape"}
  <section class="cb-card cb-rows" data-section="radius">
    <h3>{at("theme_builder_radius_roles")}</h3>
    {#each ROLES as role (role)}
      <BuilderSettingRow
        label={at(`theme_builder_radius_${role}`)}
        hint={role === "tile" ? at("theme_builder_radius_tile_hint") : undefined}
      >
        <BuilderStepSlider
          label={at(`theme_builder_radius_${role}`)}
          value={String(roleRadius(role))}
          items={role === "button"
            ? [
                ...steps([0, buttonRadiusEnd, 4], roleRadius(role)).filter(
                  (item) => Number(item.value) !== BUILDER_PILL_ROUND
                ),
                {
                  value: String(BUILDER_PILL_ROUND),
                  label: at("theme_builder_radius_pill_round"),
                },
              ]
            : steps([0, BUILDER_RADIUS_LIMIT, 4], roleRadius(role))}
          onchange={(value) => setRole(role, Number(value))}
        />
      </BuilderSettingRow>
    {/each}
    <!-- Numbers are a slider: «Round», the core's own, is the last stop. -->
    <BuilderSettingRow
      label={at("theme_builder_radius_pill")}
      hint={at("theme_builder_radius_pill_hint")}
    >
      <BuilderStepSlider
        label={at("theme_builder_radius_pill")}
        value={String(pill ?? form.pill)}
        items={[
          ...steps([0, BUILDER_RADIUS_LIMIT, 4], pill).filter(
            (item) => Number(item.value) !== BUILDER_PILL_ROUND
          ),
          { value: String(BUILDER_PILL_ROUND), label: at("theme_builder_radius_pill_round") },
        ]}
        onchange={(value) => setRole("pill", Number(value))}
      />
    </BuilderSettingRow>
  </section>
  <section class="cb-card cb-rows" data-section="border">
    <h3>{at("theme_builder_border")}</h3>
    <BuilderSettingRow label={at("theme_builder_border_width")}>
      <BuilderStepSlider
        label={at("theme_builder_border_width")}
        value={String(numberAt("style.shape.border.width", form.border))}
        items={steps(BORDER_WIDTH_RANGE)}
        onchange={setNumber("style.shape.border.width", form.border)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at("theme_builder_border_style")}
      hint={at("theme_builder_border_style_hint")}
    >
      <BuilderSegmented
        label={at("theme_builder_border_style")}
        labelHidden
        value={choiceOf("style.shape.border.style", "border_style")}
        items={options("border_style", "theme_builder_border_style")}
        onchange={setChoice("style.shape.border.style", "border_style")}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_border_color")}>
      <BuilderSegmented
        label={at("theme_builder_border_color")}
        labelHidden
        value={choiceOf("style.shape.border.color", "border_color")}
        items={options("border_color", "theme_builder_border_color")}
        onchange={setChoice("style.shape.border.color", "border_color")}
      />
    </BuilderSettingRow>
  </section>
  <section class="cb-card cb-rows" data-section="shadow">
    <h3>{at("theme_builder_shadow")}</h3>
    <div class="cb-card-body"><p class="cb-note">{at("theme_builder_shadow_hint")}</p></div>
    <BuilderSettingRow
      label={at("theme_builder_shadow_on")}
      hint={at("theme_builder_shadow_on_hint")}
      checked={cardShadow}
      onchange={(on) => setShadow("style.shape.shadow", on)}
    />
    {#if cardShadow}{@render shadowRows("style.shape.shadow")}{/if}
  </section>
  <section class="cb-card cb-rows" data-section="floating-shadows">
    <h3>{at("theme_builder_floating")}</h3>
    {#each FLOATING_SHADOW_TOKENS as token (token)}
      {const chosen = $derived(floatingShadow(keyValue(builder, `style.tokens.${token}`)))}
      <BuilderSettingRow label={at(`theme_builder_floating_${token}`)} wide>
        <BuilderSegmented
          label={at(`theme_builder_floating_${token}`)}
          labelHidden
          value={chosen}
          items={[
            "base",
            ...Object.keys(FLOATING_SHADOWS),
            ...(chosen === "own" ? ["own"] : []),
          ].map((value) => ({ value, label: at(`theme_builder_floating_${value}`) }))}
          onchange={(value) =>
            value !== "own" && set(`style.tokens.${token}`, floatingShadowValue(value))}
        />
      </BuilderSettingRow>
    {/each}
  </section>
{:else if section === "surface"}
  <section class="cb-card" data-section="material">
    <h3>{at("theme_builder_material")}</h3>
    <div class="cb-card-body">
      <BuilderOptionCards
        kind="material"
        label={at("theme_builder_material")}
        labelHidden
        value={material}
        items={options("material", "theme_builder_material", true)}
        onchange={setChoice("style.material.kind", "material")}
      >
        {#snippet drawing(item)}
          <span class="theme-material" data-material={item.value}><i></i></span>
        {/snippet}
      </BuilderOptionCards>
      {#if brought}
        <p class="cb-change theme-material-note" data-glass-background>
          <span>{at("theme_builder_material_background")}</span>
          <button type="button" onclick={onbackground}
            >{at("theme_builder_material_background_open")}</button
          >
        </p>
      {/if}
    </div>
  </section>
  {const ownBlur = $derived(GLASS_BLUR[material])}
  {#if ownBlur !== undefined}
    <section class="cb-card cb-rows" data-section="material-glass">
      <h3>{at("theme_builder_material_numbers")}</h3>
      <BuilderSettingRow label={at("theme_builder_material_blur")}>
        <BuilderStepSlider
          label={at("theme_builder_material_blur")}
          value={String(numberAt("style.material.blur", ownBlur))}
          items={steps(MATERIAL_BLUR_RANGE)}
          onchange={setNumber("style.material.blur", ownBlur)}
        />
      </BuilderSettingRow>
      <BuilderSettingRow
        label={at("theme_builder_material_fill")}
        hint={at("theme_builder_material_fill_hint")}
      >
        <BuilderStepSlider
          label={at("theme_builder_material_fill")}
          value={String(keyValue(builder, "style.material.fill") ?? "")}
          items={[
            { value: "", label: at("theme_builder_material_fill_auto") },
            ...steps(MATERIAL_FILL_RANGE).map(({ value }, index, all) => ({
              value,
              label:
                index % 4 === 0 ||
                index === all.length - 1 ||
                value === String(keyValue(builder, "style.material.fill"))
                  ? `${value}%`
                  : "",
            })),
          ]}
          onchange={(value) => set("style.material.fill", value === "" ? undefined : Number(value))}
        />
      </BuilderSettingRow>
    </section>
  {/if}
{:else if section === "buttons"}
  <section class="cb-card" data-section="button-fill">
    <h3>{at("theme_builder_button_fill")}</h3>
    <div class="cb-card-body">
      <BuilderOptionCards
        kind="button-fill"
        label={at("theme_builder_button_fill")}
        labelHidden
        value={buttonFill}
        items={options("button_fill", "theme_builder_button_fill")}
        onchange={setButtonFill}
      >
        {#snippet drawing(item)}
          <span class="theme-button" data-fill={item.value}>Aa</span>
        {/snippet}
      </BuilderOptionCards>
      <p class="cb-note">{at("theme_builder_buttons_layout_note")}</p>
    </div>
  </section>
  <section class="cb-card cb-rows" data-section="button-form">
    <h3>{at("theme_builder_button_form")}</h3>
    <BuilderSettingRow label={at("theme_builder_button_height")}>
      <BuilderStepSlider
        label={at("theme_builder_button_height")}
        value={String(numberAt("style.buttons.height", form.button))}
        items={steps(
          [BUTTON_HEIGHT_RANGE[0], BUTTON_HEIGHT_RANGE[1], 6],
          numberAt("style.buttons.height", form.button)
        )}
        onchange={setNumber("style.buttons.height", form.button)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_button_caps")}>
      <BuilderSegmented
        label={at("theme_builder_button_caps")}
        labelHidden
        value={keyValue(builder, "style.buttons.caps") ? "caps" : "written"}
        items={options("button_caps", "theme_builder_caps")}
        onchange={(value) => set("style.buttons.caps", value === "caps" ? true : undefined)}
      />
    </BuilderSettingRow>
  </section>
  <!-- None by default; a button with a shadow keeps it inside its container. -->
  <section class="cb-card cb-rows" data-section="button-shadow">
    <h3>{at("theme_builder_button_shadow")}</h3>
    <BuilderSettingRow
      label={at("theme_builder_button_shadow")}
      hint={at("theme_builder_button_shadow_hint")}
    >
      <BuilderSegmented
        label={at("theme_builder_button_shadow")}
        labelHidden
        value={buttonShadow}
        items={["none", "card", "own"]
          // «As the cards» without a shadow of the cards is no shadow.
          .filter((value) => value !== "card" || cardShadow || buttonShadow === "card")
          .map((value) => ({
            value,
            label: at(`theme_builder_button_shadow_${value}`),
          }))}
        onchange={(value) =>
          setShadow("style.buttons.shadow", value === "card" ? value : value === "own")}
      />
    </BuilderSettingRow>
    {#if buttonShadow === "own"}
      {@render shadowRows("style.buttons.shadow")}
    {/if}
  </section>
{:else if section === "progress"}
  <section class="cb-card" data-section="progress-kind">
    <h3>{at("theme_builder_progress_kind")}</h3>
    <div class="cb-card-body">
      <BuilderOptionCards
        kind="progress"
        label={at("theme_builder_progress_kind")}
        labelHidden
        value={choiceOf("style.progress.kind", "progress")}
        items={options("progress", "theme_builder_progress")}
        onchange={setChoice("style.progress.kind", "progress")}
      >
        {#snippet drawing(item)}
          <span class="theme-progress" data-progress={item.value}><i></i></span>
        {/snippet}
      </BuilderOptionCards>
    </div>
  </section>
  <section class="cb-card cb-rows" data-section="progress-form">
    <h3>{at("theme_builder_progress_form")}</h3>
    <BuilderSettingRow label={at("theme_builder_progress_height")}>
      <BuilderStepSlider
        label={at("theme_builder_progress_height")}
        value={String(numberAt("style.progress.height", form.progress))}
        items={steps(
          [PROGRESS_HEIGHT_RANGE[0], PROGRESS_HEIGHT_RANGE[1], 2],
          numberAt("style.progress.height", form.progress)
        )}
        onchange={setNumber("style.progress.height", form.progress)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at("theme_builder_threshold_low")}
      hint={at("theme_builder_threshold_low_hint")}
    >
      <BuilderStepSlider
        label={at("theme_builder_threshold_low")}
        value={String(numberAt("style.progress.thresholds.low", 80))}
        items={steps(TRAFFIC_LOW_RANGE)}
        onchange={setNumber("style.progress.thresholds.low", 80)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at("theme_builder_threshold_expiring")}
      hint={at("theme_builder_threshold_expiring_hint")}
    >
      <BuilderStepSlider
        label={at("theme_builder_threshold_expiring")}
        value={String(numberAt("style.progress.thresholds.expiring", 24))}
        items={SUB_EXPIRING_HOURS.map((hours) => ({
          value: String(hours),
          label: at("theme_builder_hours", { count: hours }),
        }))}
        onchange={setNumber("style.progress.thresholds.expiring", 24)}
      />
    </BuilderSettingRow>
  </section>
{:else}
  <section class="cb-card cb-rows" data-section="icons">
    <h3>{at("theme_builder_icons")}</h3>
    <BuilderSettingRow label={at("theme_builder_icon_stroke")}>
      <BuilderStepSlider
        label={at("theme_builder_icon_stroke")}
        value={String(numberAt("style.icons.stroke", form.stroke))}
        items={steps(ICON_STROKE_RANGE, numberAt("style.icons.stroke", form.stroke), form.stroke)}
        onchange={setNumber("style.icons.stroke", form.stroke)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow label={at("theme_builder_icon_size")}>
      <BuilderStepSlider
        label={at("theme_builder_icon_size")}
        value={String(numberAt("style.icons.size", 18))}
        items={steps([ICON_SIZE_RANGE[0], ICON_SIZE_RANGE[1], 2], numberAt("style.icons.size", 18))}
        onchange={setNumber("style.icons.size", 18)}
      />
    </BuilderSettingRow>
    <div class="cb-card-body"><p class="cb-note">{at("theme_builder_icons_menu_note")}</p></div>
  </section>
  <section class="cb-card cb-rows" data-section="icon-set">
    <h3>{at("theme_builder_icon_set")}</h3>
    <div class="cb-card-body"><p class="cb-note">{at("theme_builder_icon_set_hint")}</p></div>
    {#each ICON_SET_NAMES as name (name)}
      <ThemeIconRow
        {at}
        name={at(`theme_builder_icon_set_${name}`)}
        icon={CORE_NAV_ICONS[name]}
        value={String(keyValue(builder, `style.icons.set.${name}`) ?? "")}
        coloured={iconColor === "own"}
        {pictures}
        onchange={(url) => setIcon(name, url)}
      />
    {/each}
    {#if iconPictures}
      <BuilderSettingRow
        label={at("theme_builder_icon_color")}
        hint={at("theme_builder_icon_color_hint")}
        wide
      >
        <BuilderSegmented
          label={at("theme_builder_icon_color")}
          labelHidden
          value={iconColor || "item"}
          items={["item", "own"].map((value) => ({
            value,
            label: at(`theme_builder_icon_color_${value}`),
          }))}
          onchange={(value) => set("style.icons.color", value === "item" ? undefined : value)}
        />
      </BuilderSettingRow>
    {/if}
  </section>
{/if}

<style>
  .theme-material,
  .theme-progress {
    position: relative;
    display: block;
    width: 100%;
    max-width: 110px;
    height: 56px;
    box-sizing: border-box;
    border-radius: 9px;
    background:
      radial-gradient(
          circle,
          color-mix(in srgb, var(--admin-text) 30%, transparent) 1px,
          transparent 1.6px
        )
        0 0 / 8px 8px,
      var(--admin-bg);
  }
  .theme-material i {
    position: absolute;
    inset: 10px 14px;
    border: 1px solid var(--admin-border);
    border-radius: 8px;
    background: var(--admin-surface);
  }
  .theme-material-note {
    margin-top: 12px;
  }
  /* Glass over the ball it blurs, as the shapes lie behind it in the cabinet. */
  .theme-material:is([data-material="glass"], [data-material="crystal"]) {
    background:
      radial-gradient(
        circle at 62% 46%,
        color-mix(in srgb, var(--accent) 80%, white),
        color-mix(in oklch, var(--accent), #c04dff) 21px,
        transparent 22px
      ),
      var(--admin-bg);
  }
  .theme-material[data-material="glass"] i {
    border-color: rgb(255 255 255 / 34%);
    background: color-mix(in srgb, var(--admin-surface) 34%, transparent);
    backdrop-filter: blur(7px) saturate(1.3);
  }
  .theme-material[data-material="crystal"] i {
    border-color: rgb(255 255 255 / 55%);
    background: color-mix(in srgb, var(--admin-surface) 18%, transparent);
    backdrop-filter: blur(1.5px);
    box-shadow:
      inset 2px 0 1px rgb(255 110 195 / 60%),
      inset -2px 0 1px rgb(80 215 255 / 65%),
      inset 0 -2px 1px rgb(255 200 110 / 45%);
  }
  .theme-material[data-material="tint"] i {
    border-color: color-mix(in srgb, var(--accent) 40%, var(--admin-border));
    background: color-mix(in srgb, var(--accent) 18%, var(--admin-surface));
  }
  .theme-material[data-material="outline"] i {
    border-color: var(--accent);
    background: transparent;
  }
  .theme-button {
    display: grid;
    place-items: center;
    width: 100%;
    max-width: 110px;
    height: 40px;
    border: 1.5px solid var(--accent);
    border-radius: 9px;
    color: var(--accent-contrast, #04120a);
    font-weight: 700;
    background: linear-gradient(
      135deg,
      var(--accent),
      color-mix(in srgb, var(--accent) 76%, white)
    );
  }
  .theme-button[data-fill="flat"] {
    background: var(--accent);
  }
  .theme-button[data-fill="soft"] {
    border-color: transparent;
    background: color-mix(in srgb, var(--accent) 18%, transparent);
    color: var(--accent);
  }
  .theme-button[data-fill="raised"] {
    border-color: color-mix(in srgb, var(--accent) 82%, white);
    border-bottom: 5px solid color-mix(in srgb, var(--accent) 58%, black);
    background: var(--accent);
  }
  .theme-button[data-fill="outline"] {
    background: transparent;
    color: var(--accent);
  }
  .theme-progress {
    background: var(--admin-bg);
  }
  .theme-progress i {
    position: absolute;
    top: 24px;
    left: 12px;
    width: 64%;
    height: 8px;
    border-radius: 999px;
    background: var(--accent);
  }
  .theme-progress[data-progress="glow"] i {
    background: linear-gradient(90deg, var(--accent), color-mix(in srgb, var(--accent) 72%, white));
    box-shadow: 0 0 10px color-mix(in srgb, var(--accent) 60%, transparent);
  }
  .theme-progress[data-progress="segments"] i {
    border-radius: 2px;
    mask: repeating-linear-gradient(90deg, #000 0 12px, transparent 12px 15px);
  }
  .theme-progress[data-progress="dashes"] i {
    border-radius: 0;
    mask: repeating-linear-gradient(90deg, #000 0 5px, transparent 5px 8px);
  }
  .theme-progress[data-progress="blocks"] i {
    border-radius: 0;
    mask: repeating-linear-gradient(90deg, #000 0 8px, transparent 8px 10px);
  }
</style>
