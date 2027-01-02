<script lang="ts">
  import { Link2, Mail } from "$components/ui/icons.js";
  import Checkbox from "$components/ui/checkbox.svelte";
  import Input from "$components/ui/input.svelte";
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import CheckoutStrip from "../../parts/CheckoutStrip.svelte";
  import GiftSenderOption from "../../gifts/GiftSenderOption.svelte";
  import CheckoutPaymentNote from "./CheckoutPaymentNote.svelte";

  // How a gift reaches its receiver: by the link the buyer gets, or by a letter
  // too. A store that sends no letters has no choice, only the note. Whether the
  // receiver learns who gave it is asked in every view.
  let {
    view = "row",
    emailAvailable = false,
    byEmail = $bindable(false),
    email = $bindable(""),
    emailId = "gift-recipient-email",
    showSender = $bindable(false),
    senderName = "",
    note = "",
    label = "",
    t,
  }: {
    view?: string;
    emailAvailable?: boolean;
    byEmail?: boolean;
    email?: string;
    emailId?: string;
    showSender?: boolean;
    /** The buyer's name as the receiver would see it; without one there is nothing to allow. */
    senderName?: string;
    /** What the buyer gets after paying. */
    note?: string;
    /** The block's own caption, instead of the built-in one. */
    label?: string;
    t: Translate;
  } = $props();

  const haptics = checkoutHaptics();
  const caption = $derived(label || t("wa_co_delivery_title"));
  const options = $derived([
    {
      mail: false,
      icon: Link2,
      title: t("wa_co_delivery_link"),
      text: t("wa_co_delivery_link_hint"),
    },
    {
      mail: true,
      icon: Mail,
      title: t("wa_co_delivery_email"),
      text: t("wa_co_delivery_email_hint"),
    },
  ]);

  function choose(mail: boolean) {
    if (mail !== byEmail) haptics.selection();
    byEmail = mail;
  }
</script>

{#snippet address()}
  <Input
    id={emailId}
    aria-label={t("wa_gift_recipient_email")}
    type="email"
    required
    autocomplete="off"
    bind:value={email}
    placeholder={t("wa_gift_recipient_email")}
  />
{/snippet}

{#snippet sender()}
  {#if senderName}<GiftSenderOption bind:checked={showSender} name={senderName} {t} />{/if}
{/snippet}

{#if view === "strip" && emailAvailable}
  <CheckoutStrip
    cells={options.map((option) => ({
      key: option.mail ? "mail" : "link",
      label: caption,
      text: option.title,
    }))}
    selectedKey={byEmail ? "mail" : "link"}
    label={caption}
    onSelect={(key) => choose(key === "mail")}
  />
  {#if byEmail}{@render address()}{/if}
  {@render sender()}
  <p class="co-text">{t("wa_co_delivery_note")}</p>
{:else if view === "tiles" && emailAvailable}
  <span class="checkout-block-caption">{caption}</span>
  <div
    class="co-tiles co-delivery-tiles"
    role="radiogroup"
    aria-label={caption}
    {@attach radioGroupKeys}
  >
    {#each options as { mail, icon: Icon, title, text } (mail)}
      <button
        type="button"
        class={["co-tile", { "is-active": byEmail === mail }]}
        role="radio"
        aria-checked={byEmail === mail}
        style:--co-span={3}
        onclick={() => choose(mail)}
      >
        <Icon size={24} class="co-tile-icon" />
        <span class="co-tile-copy">
          <b class="co-tile-name">{title}</b>
          <span class="co-tile-text">{text}</span>
        </span>
      </button>
    {/each}
  </div>
  {#if byEmail}{@render address()}{/if}
  {@render sender()}
  <p class="co-text">{t("wa_co_delivery_note")}</p>
{:else}
  {#if label}<span class="checkout-block-caption">{label}</span>{/if}
  <CheckoutPaymentNote text={note}>
    {#if emailAvailable}
      <label class="co-gift-email">
        <Checkbox checked={byEmail} onCheckedChange={choose} />
        {t("wa_gift_send_email")}
      </label>
      {#if byEmail}{@render address()}{/if}
    {/if}
    {@render sender()}
  </CheckoutPaymentNote>
{/if}
