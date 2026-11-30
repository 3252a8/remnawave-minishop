<script lang="ts">
  import PaymentMethodIcon from "./PaymentMethodIcon.svelte";
  import { LockKeyhole as LockIcon } from "$components/ui/icons.js";
  import { Tooltip } from "$components/ui/primitives.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import { paymentMethodMinimum, TELEGRAM_STARS_MINI_APP_REQUIRED } from "$lib/webapp/tariffs.js";
  import type { PaymentMethod, StringAction, Translate } from "$lib/webapp/types.js";

  let {
    methods = [],
    selectedMethod = "",
    disabled = false,
    t = (key) => key,
    onSelect = () => {},
  }: {
    methods?: PaymentMethod[];
    selectedMethod?: string;
    disabled?: boolean;
    t?: Translate;
    onSelect?: StringAction;
  } = $props();

  function methodId(method: PaymentMethod): string {
    return String(method?.id || "");
  }

  function methodTitle(method: PaymentMethod) {
    return typeof method?.name === "string" && method.name
      ? method.name
      : t("wa_method_other_title");
  }

  function disabledTitle(method: PaymentMethod) {
    if (!method?.disabled) return "";
    if (typeof method.disabled_message === "string" && method.disabled_message)
      return method.disabled_message;
    if (method.disabled_reason === TELEGRAM_STARS_MINI_APP_REQUIRED) {
      return t(
        "wa_payment_stars_telegram_required",
        {},
        "Open Minishop from the bot in Telegram to pay with Stars"
      );
    }
    const minimum = paymentMethodMinimum(method);
    if (!minimum) return "";
    const amount = minimum.text || formatMoney(minimum.amount, minimum.currency);
    return t("wa_payment_method_minimum", { amount }, `Minimum payment amount: ${amount}`);
  }

  function requiresTelegramMiniApp(method: PaymentMethod) {
    return method.disabled_reason === TELEGRAM_STARS_MINI_APP_REQUIRED;
  }
</script>

<div
  class:method-grid-single={methods.length === 1}
  class:method-grid-many={methods.length > 2}
  class="method-grid"
>
  {#each methods as method (methodId(method))}
    {@const id = methodId(method)}
    {@const disabledMessage = disabledTitle(method)}
    {#if !disabled && method.disabled && disabledMessage}
      <Tooltip.Root>
        <Tooltip.Trigger
          aria-disabled="true"
          aria-label={`${methodTitle(method)}: ${disabledMessage}`}
          class={`method-card disabled${selectedMethod === id ? " active" : ""}`}
          type="button"
          onclick={(event) => event.preventDefault()}
        >
          <span class="method-card-main">
            <PaymentMethodIcon {method} size={19} />
            <strong>{methodTitle(method)}</strong>
            {#if requiresTelegramMiniApp(method)}
              <LockIcon size={16} />
            {/if}
          </span>
        </Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content class="payment-method-tooltip" role="tooltip" side="top">
            {disabledMessage}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    {:else}
      <button
        class:active={selectedMethod === id}
        class:disabled={disabled || method.disabled}
        class="method-card"
        disabled={disabled || method.disabled}
        type="button"
        onclick={() => !disabled && !method.disabled && onSelect(id)}
      >
        <span class="method-card-main">
          <PaymentMethodIcon {method} size={19} />
          <strong>{methodTitle(method)}</strong>
        </span>
      </button>
    {/if}
  {/each}
</div>
