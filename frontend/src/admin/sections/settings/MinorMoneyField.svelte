<script lang="ts">
  import { untrack } from "svelte";
  import { Input } from "$components/ui/index.js";
  import { currencyScale, majorInputToMinor, minorToMajorInput } from "$lib/admin/money";

  type Props = {
    /** Stored amount in minor units (2500), or "" while the field is unset. */
    value: string | number;
    currency?: string | null;
    min?: number | null;
    max?: number | null;
    ariaLabel: string;
    placeholder?: string;
    onValueChange: (minor: number | "") => void;
  };

  let {
    value,
    currency,
    min = null,
    max = null,
    ariaLabel,
    placeholder = "",
    onValueChange,
  }: Props = $props();

  const scale = $derived(currencyScale(currency));
  // The admin's own text ("12." or "12.50") stays in the box while it still means the
  // stored amount; a reset or a reload replaces it with the stored value.
  let typed = $state("");
  const text = $derived.by(() => {
    const stored = minorToMajorInput(value, scale);
    const own = untrack(() => typed);
    return majorInputToMinor(own, scale) === majorInputToMinor(stored, scale) ? own : stored;
  });
</script>

<Input
  class="input"
  type="number"
  aria-label={ariaLabel}
  step={10 ** -scale}
  min={min === null ? undefined : min / 10 ** scale}
  max={max === null ? undefined : max / 10 ** scale}
  {placeholder}
  value={text}
  oninput={(event) => {
    typed = event.currentTarget.value;
    onValueChange(majorInputToMinor(typed, scale));
  }}
/>
