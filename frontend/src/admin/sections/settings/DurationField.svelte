<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import {
    DURATION_UNITS,
    durationSize,
    durationUnitOf,
    toSeconds,
    type DurationUnit,
  } from "$lib/admin/settingsDuration";
  import type { Translate } from "$lib/webapp/types";

  // A setting kept in seconds, shown in the unit it is a round number of. Another unit
  // keeps the number typed: «5» minutes turned to hours are five hours.
  let {
    at,
    label,
    value,
    fallback,
    onchange,
  }: {
    at: Translate;
    label: string;
    value: string | number;
    /** The value an empty field works as, in seconds. */
    fallback?: unknown;
    onchange: (seconds: number | "") => void;
  } = $props();

  let chosen = $state<DurationUnit | null>(null);
  /** What is being typed: «1.» must not turn into «1» under the cursor. */
  let typed = $state<string | null>(null);
  const empty = $derived(value === "");
  const unit = $derived(chosen ?? durationUnitOf(empty ? fallback : value));
  const shown = $derived(
    typed ?? (empty ? "" : String(Number((Number(value) / durationSize(unit)).toFixed(3))))
  );
  const placeholder = $derived.by(() => {
    const seconds = Number(fallback);
    if (fallback == null || fallback === "" || !Number.isFinite(seconds)) return "";
    const amount = Number((seconds / durationSize(unit)).toFixed(3));
    return at("settings_default_value", { value: amount }, `Default: ${amount}`);
  });
  const units = $derived(
    DURATION_UNITS.map(({ id }) => ({ value: id, label: at(`settings_unit_${id}`, {}, id) }))
  );

  function type(event: Event): void {
    typed = (event.currentTarget as HTMLInputElement).value;
    chosen = unit;
    onchange(toSeconds(typed, unit));
  }
  function choose(next: string): void {
    const amount = shown;
    chosen = next as DurationUnit;
    if (amount) onchange(toSeconds(amount, chosen));
  }
</script>

<div class="duration-field">
  <Input
    class="input"
    type="number"
    min="0"
    step="any"
    aria-label={label}
    value={shown}
    {placeholder}
    oninput={type}
    onblur={() => (typed = null)}
  />
  <AdminSelect
    class="duration-field-unit"
    value={unit}
    items={units}
    ariaLabel={at("settings_unit", { name: label }, `Unit: ${label}`)}
    onValueChange={choose}
  />
</div>

<style>
  .duration-field {
    display: grid;
    grid-template-columns: minmax(72px, 1fr) minmax(104px, auto);
    flex: 1 1 180px;
    gap: 8px;
    min-width: 0;
  }
</style>
