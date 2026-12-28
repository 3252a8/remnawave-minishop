<script lang="ts">
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import { ChevronRight, LockKeyhole } from "$components/ui/icons.js";
  import PaymentMethodIcon from "$components/patterns/webapp/PaymentMethodIcon.svelte";
  import { paymentMethodDisabledReason } from "$lib/webapp/paymentMethodReason.js";
  import type { PaymentMethod, StringAction, Translate } from "$lib/webapp/types.js";
  import { lockedForGood, MAX_BIG_TILES, methodsInReach } from "../methodTiles.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { revealInCheckout } from "../revealInCheckout.js";
  import { tileSpans } from "../tileSpans.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";
  import { withoutRepeats } from "../uniqueKeys.js";

  let {
    methods: listed = [],
    offered = [],
    selectedMethod = "",
    view = "list",
    disabled = false,
    unused = false,
    label = "",
    t,
    onSelect,
  }: {
    methods?: PaymentMethod[];
    /** Every method of this window, where `methods` leaves some out (a promo code, a balance). */
    offered?: PaymentMethod[];
    selectedMethod?: string;
    view?: string;
    disabled?: boolean;
    /** Nothing is charged from a method (a balance covers it all): none is shown as chosen. */
    unused?: boolean;
    /** Replaces the default caption. */
    label?: string;
    t: Translate;
    onSelect: StringAction;
  } = $props();

  let open = $state(false);
  // A strip needs the width of an order column; on a phone it is one row that opens.
  const frame = checkoutFrame();
  const strip = $derived(view === "strip" && frame.wide && !unused);
  // A method is chosen by its id: a second one with the same id offers nothing new.
  const methods = $derived(withoutRepeats(listed, (method) => String(method.id || "")));
  const caption = $derived(label || t("wa_payment_method"));
  const selected = $derived(
    methods.find((method) => String(method.id || "") === String(selectedMethod || ""))
  );

  // Tiles. Their size is decided once by what this window can offer, and a list
  // that gets shorter in between keeps it: nothing the customer picks or types
  // here turns big tiles into small ones.
  const reach = $derived(methodsInReach(offered.length ? offered : methods));
  let most = 0;
  const compact = $derived.by(() => {
    most = Math.max(most, reach.length);
    return most > MAX_BIG_TILES;
  });
  // A locked method needs room for its reason: a row of its own under the ones
  // that can be picked. A small tile has that room beside its icon, so there only
  // a method that cannot be unlocked here leaves its place.
  const apart = (method: PaymentMethod) =>
    compact ? lockedForGood(method) : Boolean(method.disabled);
  const inGrid = $derived(methods.filter((method) => !apart(method)));
  const tiles = $derived([...inGrid, ...methods.filter(apart)]);
  // A third of a phone holds about ten letters: a longer word gets half of it.
  const longName = $derived(reach.some((method) => /[^\s-]{11}/u.test(title(method))));
  const spans = $derived(tileSpans(inGrid.length, compact || longName));

  function title(method: PaymentMethod | undefined): string {
    return typeof method?.name === "string" && method.name
      ? method.name
      : t("wa_method_other_title");
  }

  const isChosen = (method: PaymentMethod) =>
    !unused && String(method.id || "") === String(selectedMethod || "");

  function pick(method: PaymentMethod) {
    if (method.disabled || disabled) return;
    onSelect(String(method.id || ""));
    open = false;
  }
</script>

<!-- Arrow keys pick a method in an open list; inside the row a pick closes it. -->
{#snippet list(keys: boolean)}
  <div
    class={["co-option-list co-method-list", { "is-unused": unused }]}
    role="radiogroup"
    aria-label={t("wa_payment_method")}
    {@attach keys && radioGroupKeys}
  >
    {#each methods as method (String(method.id || ""))}
      {const reason = $derived(paymentMethodDisabledReason(method, t))}
      {const active = $derived(isChosen(method))}
      <button
        type="button"
        class={["co-option co-method-row", { "is-active": active }]}
        role="radio"
        aria-checked={active}
        disabled={disabled || Boolean(method.disabled)}
        onclick={() => pick(method)}
      >
        <span class="co-radio" aria-hidden="true"></span>
        <PaymentMethodIcon {method} size={18} class="co-method-icon" />
        <span class="co-option-main">
          <span class="co-option-title"><b>{title(method)}</b></span>
          {#if reason}<span class="co-option-sub co-method-reason">{reason}</span>{/if}
        </span>
        {#if method.disabled}<LockKeyhole size={14} />{/if}
      </button>
    {/each}
  </div>
{/snippet}

{#if strip}
  <CheckoutStrip
    cells={methods.map((method) => ({
      key: String(method.id || ""),
      label: frame.glass ? "" : caption,
      text: title(method),
      hint: paymentMethodDisabledReason(method, t),
      disabled: Boolean(method.disabled),
    }))}
    selectedKey={String(selectedMethod || "")}
    label={t("wa_payment_method")}
    caption={frame.glass ? caption : ""}
    {disabled}
    {onSelect}
  />
{:else if view === "row" || view === "strip"}
  <div class={["co-disclosure", { "is-open": open }]}>
    <button
      type="button"
      class="co-row-button"
      aria-expanded={open}
      {disabled}
      onclick={() => (open = !open)}
    >
      <span class="co-row-label">{caption}</span>
      <span class="co-row-value">
        {#if unused}
          {t("wa_co_method_unused")}
        {:else}
          <PaymentMethodIcon method={selected} size={16} class="co-method-icon" />
          {title(selected)}
        {/if}
        <ChevronRight size={16} />
      </span>
    </button>
    {#if open}
      <div class="co-disclosure-body" {@attach revealInCheckout}>{@render list(false)}</div>
    {/if}
  </div>
{:else if view === "tiles"}
  <span class="checkout-block-caption">{caption}</span>
  <div
    class={["co-tiles co-method-tiles", { "is-compact": compact, "is-unused": unused }]}
    role="radiogroup"
    aria-label={t("wa_payment_method")}
    {@attach radioGroupKeys}
  >
    {#each tiles as method, index (String(method.id || ""))}
      {const reason = $derived(paymentMethodDisabledReason(method, t))}
      {const active = $derived(isChosen(method))}
      <button
        type="button"
        class={[
          "co-tile co-method-tile",
          { "is-active": active, "is-locked": method.disabled, "is-apart": apart(method) },
        ]}
        role="radio"
        aria-checked={active}
        disabled={disabled || Boolean(method.disabled)}
        style:--co-span={spans[index] || null}
        onclick={() => pick(method)}
      >
        <PaymentMethodIcon {method} size={compact ? 22 : 24} class="co-method-icon" />
        <span class="co-tile-copy">
          <span class="co-tile-title">{title(method)}</span>
          {#if reason}<span class="co-method-reason">{reason}</span>{/if}
        </span>
        {#if method.disabled}<LockKeyhole size={16} class="co-tile-lock" />{/if}
      </button>
    {/each}
  </div>
{:else}
  <span class="checkout-block-caption">{caption}</span>
  {@render list(true)}
{/if}
