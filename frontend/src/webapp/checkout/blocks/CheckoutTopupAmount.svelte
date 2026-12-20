<script lang="ts">
  import { WalletCards } from "$components/ui/icons.js";
  import Input from "$components/ui/input.svelte";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { moneyParts } from "../checkoutMoney.js";
  import { withoutRepeats } from "../uniqueKeys.js";

  // Balance top-up in a checkout template: the current balance, the amount
  // and quick presets. The balance top-up window and the editor preview
  // both draw it.
  let {
    balance,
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
    balance: number;
    /** The amount as typed. */
    value: string;
    /** The amount it stands for, to mark the matching preset. */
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

  const inputId = $props.id();
  const sums = $derived(withoutRepeats(presets, Number));
  const symbol = $derived(moneyParts(0, currency).sign.trim());
  const plain = (amount: number) => moneyParts(amount, currency).figures;
</script>

<div class="co-topup">
  <div class="co-topup-current">
    <span class="co-topup-icon"><WalletCards size={20} /></span>
    <span class="co-option-main">
      <span class="co-option-sub">{t("wa_balance_available")}</span>
      <b>{formatMoney(balance, currency)}</b>
    </span>
  </div>
  <div class="co-topup-field">
    <label for={inputId}>{t("wa_balance_topup_amount")}</label>
    <div class="co-topup-input">
      <Input
        id={inputId}
        class="co-topup-amount"
        inputmode="decimal"
        maxlength={24}
        {value}
        {disabled}
        oninput={(event) => onInput(event.currentTarget.value)}
      />
      <b aria-hidden="true">{symbol}</b>
    </div>
    {#if maximum > 0}
      <small
        >{t("wa_balance_topup_limits", {
          min: plain(minimum),
          max: formatMoney(maximum, currency),
        })}</small
      >
    {/if}
    {#if error}<small class="co-topup-error" role="alert">{error}</small>{/if}
  </div>
  {#if presets.length}
    <!-- The same buttons as beside the amount in large print: every surface dresses them. -->
    <div
      class="co-sum-presets"
      data-count={sums.length}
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
</div>

<style>
  .co-topup {
    display: grid;
    gap: var(--co-gap, 14px);
    min-width: 0;
  }
  .co-topup-current {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: var(--co-pad, 14px);
    border-radius: var(--co-radius-tile, calc(var(--radius-control) + 4px));
    background: color-mix(in srgb, var(--accent) 12%, var(--co-surface, var(--panel-2)));
  }
  .co-topup-current b {
    font-size: 20px;
  }
  .co-topup-icon {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    flex: none;
    border-radius: var(--radius-inner, 10px);
    background: color-mix(in srgb, var(--accent) 15%, var(--panel));
    color: var(--accent);
  }
  .co-topup-field {
    display: grid;
    gap: 6px;
    min-width: 0;
  }
  .co-topup-field label {
    font-weight: 700;
  }
  .co-topup-field small {
    color: var(--muted);
  }
  .co-topup-field .co-topup-error {
    color: var(--danger);
  }
  .co-topup-input {
    position: relative;
  }
  .co-topup-input :global(.co-topup-amount) {
    box-sizing: border-box;
    width: 100%;
    min-height: var(--co-row, 52px);
    padding: 0 44px 0 var(--co-pad, 14px);
    border: 1px solid var(--border);
    border-radius: var(--co-radius-tile, calc(var(--radius-control) + 4px));
    background: var(--co-surface, var(--panel-2));
    color: var(--text);
    font: inherit;
    font-size: 18px;
    font-weight: 700;
  }
  .co-topup-input b {
    position: absolute;
    top: 50%;
    right: var(--co-pad, 14px);
    translate: 0 -50%;
    color: var(--muted);
  }
  .co-topup :global(.co-sum-presets) {
    margin-top: 0;
  }

  /* Among thin lines the balance is a row like the others, not a card. */
  :global(.checkout[data-edges="lines"]) .co-topup-current {
    padding: 0 0 12px;
    border-bottom: 1px solid var(--border);
    border-radius: 0;
    background: none;
  }
  :global(.checkout[data-edges="lines"]) .co-topup-icon {
    display: none;
  }
  :global(.checkout[data-edges="lines"]) .co-topup-current .co-option-main {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 2px 12px;
  }
  :global(.checkout[data-edges="lines"]) .co-topup-current :is(b, .co-option-sub) {
    font-size: 15px;
  }
  :global(.checkout[data-edges="lines"]) .co-topup-field label {
    color: var(--muted);
    font-size: 15px;
    font-weight: 400;
  }
</style>
