<script lang="ts">
  import Input from "$components/ui/input.svelte";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { withoutRepeats } from "../uniqueKeys.js";
  import { moneyParts } from "../checkoutMoney.js";
  import CheckoutMoney from "./CheckoutMoney.svelte";

  // Balance top-up with the amount in large print: the number itself is the
  // field. Away from the keyboard it is shown grouped ("1 000") and rolls to a
  // preset; while typing the field shows exactly what was typed.
  let {
    balance,
    value,
    selected = null,
    settled = 0,
    presets = [],
    minimum = 0,
    maximum = 0,
    currency = "RUB",
    rolling = false,
    animated = false,
    disabled = false,
    error = "",
    t,
    onInput,
    onFocus,
    onPreset,
  }: {
    balance: number;
    /** The amount as typed. */
    value: string;
    /** The amount it stands for, or null when it is not a number. */
    selected?: number | null;
    /** The same amount once the typing has paused, as the pay button shows it. */
    settled?: number;
    presets?: number[];
    minimum?: number;
    maximum?: number;
    currency?: string;
    /** A preset was just picked: its number covers the field until it is edited. */
    rolling?: boolean;
    animated?: boolean;
    disabled?: boolean;
    error?: string;
    t: Translate;
    onInput: (value: string) => void;
    onFocus: () => void;
    onPreset: (value: number) => void;
  } = $props();

  const inputId = $props.id();
  const sums = $derived(withoutRepeats(presets, Number));
  let focused = $state(false);

  const symbol = $derived(moneyParts(0, currency).sign.trim());
  const plain = (amount: number) => moneyParts(amount, currency).figures;
  const covered = $derived(selected !== null && (rolling || !focused));
  const shown = $derived(covered && selected !== null ? plain(selected) : value);
  // The line in ems of its own print: figures, the gap and the smaller currency sign.
  const width = $derived(Math.max(1, shown.length) * 0.62 + symbol.length * 0.4 + 0.2);
  const inRange = $derived(selected !== null && selected >= minimum && selected <= maximum);
  // A sum that cannot be paid adds nothing: the line then names the balance as it is.
  const after = $derived(balance + (inRange ? settled || selected || 0 : 0));
</script>

<div class="co-sum">
  <label class="co-sum-label" for={inputId}>{t("wa_balance_topup_amount")}</label>
  <div class="co-sum-box">
    <div class="co-sum-line" style:--co-sum-width={width}>
      <span class={["co-sum-field", { "is-covered": covered }]}>
        <span class="co-sum-size" aria-hidden="true">{shown || "0"}</span>
        <Input
          id={inputId}
          class="co-sum-input"
          inputmode="decimal"
          maxlength={24}
          size={1}
          {value}
          {disabled}
          aria-describedby={`${inputId}-hint`}
          oninput={(event) => onInput(event.currentTarget.value)}
          onfocus={() => {
            focused = true;
            onFocus();
          }}
          onblur={() => (focused = false)}
        />
        {#if selected !== null}
          <span class="co-sum-roll" aria-hidden="true">
            <CheckoutMoney amount={selected} {currency} sign={false} {animated} replaceAnimations />
          </span>
        {/if}
      </span>
      <b class="co-sum-currency" aria-hidden="true">{symbol}</b>
    </div>
  </div>
  <p class="co-sum-after">
    {t(inRange ? "wa_co_topup_becomes" : "wa_co_topup_current")}:
    <b><CheckoutMoney amount={after} {currency} {animated} /></b>
  </p>
  {#if presets.length}
    <div
      class="co-sum-presets"
      data-count={presets.length}
      role="group"
      aria-label={t("wa_co_topup_presets")}
    >
      {#each sums as preset (preset)}
        <button
          type="button"
          class={{ "is-active": selected === preset }}
          aria-pressed={selected === preset}
          aria-label={`+${formatMoney(preset, currency)}`}
          {disabled}
          onclick={() => onPreset(preset)}>{plain(preset)}</button
        >
      {/each}
    </div>
  {/if}
  <p class="co-sum-hint" id={`${inputId}-hint`}>
    {#if maximum > 0}
      <span class={{ "is-crossed": selected !== null && !inRange }}>
        {t("wa_balance_topup_limits", {
          min: plain(minimum),
          max: formatMoney(maximum, currency),
        })}
      </span>
    {/if}
    {#if error}<span class="co-topup-error" role="alert">{error}</span>{/if}
  </p>
</div>
