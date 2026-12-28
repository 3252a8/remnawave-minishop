<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";
  import Input from "$components/ui/input.svelte";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { moneyParts } from "../checkoutMoney.js";
  import { withoutRepeats } from "../uniqueKeys.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";

  // Ready sums of a top-up as a strip, with a row under it for any other sum.
  let {
    value,
    selected = null,
    presets = [],
    minimum = 0,
    maximum = 0,
    currency = "RUB",
    disabled = false,
    error = "",
    t,
    onInput,
    onPreset,
  }: {
    /** The amount as typed. */
    value: string;
    selected?: number | null;
    presets?: number[];
    minimum?: number;
    maximum?: number;
    currency?: string;
    disabled?: boolean;
    error?: string;
    t: Translate;
    onInput: (value: string) => void;
    onPreset: (value: number) => void;
  } = $props();

  const frame = checkoutFrame();
  const inputId = $props.id();
  const sums = $derived(withoutRepeats(presets, Number));
  // Without ready sums there is nothing to open the field from.
  let opened = $state(false);
  const open = $derived(opened || !sums.length);
  const plain = (amount: number) => moneyParts(amount, currency).figures;
  const crossed = $derived(selected !== null && (selected < minimum || selected > maximum));

  function pickPreset(key: string) {
    opened = false;
    onPreset(Number(key));
  }
</script>

{#if sums.length}
  <CheckoutStrip
    cells={sums.map((sum) => ({
      key: String(sum),
      label: frame.glass ? t("wa_co_topup_sum") : "",
      text: plain(sum),
    }))}
    selectedKey={!opened && selected !== null ? String(selected) : null}
    label={t("wa_co_topup_presets")}
    {disabled}
    onSelect={pickPreset}
  />
{/if}
{#if open}
  <div class="co-other-sum">
    <label class="co-row-label" for={inputId}>{t("wa_co_topup_other")}</label>
    <!-- svelte-ignore a11y_autofocus -->
    <Input
      id={inputId}
      inputmode="decimal"
      maxlength={24}
      autofocus={opened}
      {value}
      {disabled}
      aria-describedby={`${inputId}-hint`}
      oninput={(event) => onInput(event.currentTarget.value)}
    />
  </div>
  <p class="co-strip-note" id={`${inputId}-hint`}>
    {#if maximum > 0}
      <span class={{ "is-crossed": crossed }}>
        {t("wa_balance_topup_limits", {
          min: plain(minimum),
          max: formatMoney(maximum, currency),
        })}
      </span>
    {/if}
    {#if error}<span class="co-topup-error" role="alert">{error}</span>{/if}
  </p>
{:else}
  <div class="co-disclosure">
    <button type="button" class="co-row-button" {disabled} onclick={() => (opened = true)}>
      <span class="co-row-label">{t("wa_co_topup_other")}</span>
      <span class="co-row-value">{t("wa_co_enter")}<ChevronRight size={16} /></span>
    </button>
  </div>
{/if}
