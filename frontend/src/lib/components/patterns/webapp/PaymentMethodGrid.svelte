<script lang="ts">
  import PaymentMethodIcon from "./PaymentMethodIcon.svelte";
  import { LockKeyhole as LockIcon } from "$components/ui/icons.js";
  import { Tooltip } from "$components/ui/primitives.js";
  import { floatingLook, type FloatingLook } from "$lib/webapp/floatingLook.js";
  import { paymentMethodDisabledReason } from "$lib/webapp/paymentMethodReason.js";
  import { TELEGRAM_STARS_MINI_APP_REQUIRED } from "$lib/webapp/tariffs.js";
  import type { PaymentMethod, StringAction, Translate } from "$lib/webapp/types.js";

  let root = $state<HTMLElement | null>(null);
  let look = $state.raw<FloatingLook>({});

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

  function requiresTelegramMiniApp(method: PaymentMethod) {
    return method.disabled_reason === TELEGRAM_STARS_MINI_APP_REQUIRED;
  }
</script>

<div
  bind:this={root}
  class={[
    "method-grid",
    { "method-grid-single": methods.length === 1, "method-grid-many": methods.length > 2 },
  ]}
>
  {#each methods as method (methodId(method))}
    {const id = $derived(methodId(method))}
    {const disabledMessage = $derived(paymentMethodDisabledReason(method, t))}
    {#if !disabled && method.disabled && disabledMessage}
      <Tooltip.Root
        onOpenChange={(open) => {
          if (open) look = floatingLook(root);
        }}
      >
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
          <Tooltip.Content {...look} class="payment-method-tooltip" role="tooltip" side="top">
            {disabledMessage}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    {:else}
      <button
        class={[
          "method-card",
          { active: selectedMethod === id, disabled: disabled || method.disabled },
        ]}
        data-part="tile"
        data-state={selectedMethod === id
          ? "active"
          : disabled || method.disabled
            ? "disabled"
            : undefined}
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
