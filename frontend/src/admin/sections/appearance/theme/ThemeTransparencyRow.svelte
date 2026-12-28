<script lang="ts">
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";

  // The token --theme-transparency: the core draws nothing by it, a theme's own CSS may.
  let {
    at,
    value,
    base,
    reset,
    onchange,
  }: {
    at: Translate;
    /** The theme's value in percent; none when it sets none. */
    value: number | undefined;
    /** What stands without a value of the theme's own, where there is such. */
    base?: number;
    reset?: { label: string; onclick: () => void };
    onchange: (value: number | undefined) => void;
  } = $props();

  const shown = $derived(value ?? base);
  const steps = $derived(
    [...new Set([...Array.from({ length: 11 }, (_, step) => step * 10), ...(shown ? [shown] : [])])]
      .sort((a, b) => a - b)
      .map((step) => ({ value: String(step), label: `${step}%` }))
  );
</script>

<BuilderSettingRow
  label={at("theme_builder_transparency")}
  hint={at("theme_builder_transparency_hint")}
  {reset}
>
  <BuilderStepSlider
    label={at("theme_builder_transparency")}
    value={shown === undefined ? "" : String(shown)}
    items={base === undefined
      ? [{ value: "", label: at("theme_builder_transparency_none") }, ...steps]
      : steps}
    onchange={(next) => onchange(next === "" ? undefined : Number(next))}
  />
</BuilderSettingRow>
