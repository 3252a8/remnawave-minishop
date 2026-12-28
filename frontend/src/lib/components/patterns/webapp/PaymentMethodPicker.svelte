<script lang="ts">
  import PaymentMethodIcon from "./PaymentMethodIcon.svelte";
  import { Check, ChevronsUpDown, LockKeyhole } from "$components/ui/icons.js";

  import { Select, Tooltip } from "$components/ui/primitives.js";
  import { floatingLook, type FloatingLook } from "$lib/webapp/floatingLook.js";
  import { paymentMethodDisabledReason } from "$lib/webapp/paymentMethodReason.js";
  import type { PaymentMethod, StringAction, Translate } from "$lib/webapp/types.js";
  import PaymentMethodGrid from "./PaymentMethodGrid.svelte";

  let {
    methods = [],
    selectedMethod = "",
    mode = "dropdown",
    disabled = false,
    label = "",
    t = (key) => key,
    onSelect = () => {},
  }: {
    methods?: PaymentMethod[];
    selectedMethod?: string;
    mode?: "dropdown" | "buttons" | string;
    disabled?: boolean;
    /** Replaces the default caption of the dropdown. */
    label?: string;
    t?: Translate;
    onSelect?: StringAction;
  } = $props();

  let openDisabledTooltipMethod = $state("");
  let root = $state<HTMLElement | null>(null);
  let look = $state.raw<FloatingLook>({});

  const selected = $derived(
    methods.find((method) => String(method.id || "") === String(selectedMethod || ""))
  );

  function methodTitle(method: PaymentMethod | undefined): string {
    return typeof method?.name === "string" && method.name
      ? method.name
      : t("wa_method_other_title");
  }

  function methodId(method: PaymentMethod): string {
    return String(method.id || "");
  }

  function handleDisabledTooltipOpenChange(method: PaymentMethod, open: boolean): void {
    const id = methodId(method);
    if (open) {
      openDisabledTooltipMethod = id;
    } else if (openDisabledTooltipMethod === id) {
      openDisabledTooltipMethod = "";
    }
  }

  function showDisabledTooltip(event: Event, method: PaymentMethod): void {
    event.preventDefault();
    event.stopPropagation();
    openDisabledTooltipMethod = methodId(method);
  }

  function handleDisabledTooltipKeydown(event: KeyboardEvent, method: PaymentMethod): void {
    if (event.key !== "Enter" && event.key !== " ") return;
    showDisabledTooltip(event, method);
  }
</script>

{#if mode === "buttons"}
  <PaymentMethodGrid {methods} {selectedMethod} {disabled} {t} {onSelect} />
{:else}
  <div class="payment-method-picker" bind:this={root}>
    <span class="payment-method-picker-label"
      >{label || t("wa_payment_method", {}, "Payment method")}</span
    >
    <Select.Root
      type="single"
      {disabled}
      value={selectedMethod}
      items={methods.map((method) => ({
        value: methodId(method),
        label: methodTitle(method),
        disabled: Boolean(method.disabled),
      }))}
      onValueChange={onSelect}
      onOpenChange={(open) => {
        if (open) look = floatingLook(root);
        else openDisabledTooltipMethod = "";
      }}
    >
      <Select.Trigger
        class="payment-method-select-trigger"
        data-part-base="field"
        aria-label={t("wa_payment_method", {}, "Payment method")}
      >
        <PaymentMethodIcon
          method={selected}
          size={16}
          class="payment-method-select-provider-icon"
        />
        <span>{methodTitle(selected)}</span>
        <ChevronsUpDown size={16} />
      </Select.Trigger>
      <Select.Portal>
        <Select.Content
          {...look}
          class="payment-method-select-content"
          side="bottom"
          align="start"
          sideOffset={6}
          collisionPadding={12}
        >
          <Select.Viewport class="payment-method-select-viewport">
            {#each methods as method (String(method.id || ""))}
              {const disabledMessage = $derived(paymentMethodDisabledReason(method, t))}
              {#if disabledMessage}
                <Tooltip.Root
                  open={openDisabledTooltipMethod === methodId(method)}
                  onOpenChange={(open) => handleDisabledTooltipOpenChange(method, open)}
                  delayDuration={180}
                  disableCloseOnTriggerClick
                >
                  <Tooltip.Trigger>
                    {#snippet child({ props })}
                      <div
                        {...props}
                        role="button"
                        tabindex="0"
                        aria-label={`${methodTitle(method)}: ${disabledMessage}`}
                        class="payment-method-disabled-tooltip-trigger"
                        onpointerup={(event) => showDisabledTooltip(event, method)}
                        onclick={(event) => showDisabledTooltip(event, method)}
                        onkeydown={(event) => handleDisabledTooltipKeydown(event, method)}
                      >
                        <Select.Item
                          value={methodId(method)}
                          label={methodTitle(method)}
                          disabled
                          aria-hidden="true"
                          class="payment-method-select-item"
                        >
                          <PaymentMethodIcon
                            {method}
                            size={16}
                            class="payment-method-select-provider-icon"
                          />
                          <span>{methodTitle(method)}</span>
                          <LockKeyhole size={14} />
                        </Select.Item>
                      </div>
                    {/snippet}
                  </Tooltip.Trigger>
                  <Tooltip.Portal>
                    <Tooltip.Content
                      {...look}
                      class="payment-method-tooltip"
                      role="tooltip"
                      side="top"
                    >
                      {disabledMessage}
                    </Tooltip.Content>
                  </Tooltip.Portal>
                </Tooltip.Root>
              {:else}
                <Select.Item
                  value={methodId(method)}
                  label={methodTitle(method)}
                  disabled={Boolean(method.disabled)}
                  class="payment-method-select-item"
                >
                  <PaymentMethodIcon
                    {method}
                    size={16}
                    class="payment-method-select-provider-icon"
                  />
                  <span>{methodTitle(method)}</span>
                  {#if method.disabled}
                    <LockKeyhole size={14} />
                  {:else}
                    <Check size={15} class="payment-method-select-check" />
                  {/if}
                </Select.Item>
              {/if}
            {/each}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  </div>
{/if}
