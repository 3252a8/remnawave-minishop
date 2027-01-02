<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { ArrowRight, Ban, CheckCircle2, Clock, Gift, Mail } from "$components/ui/icons.js";
  import type { CopyTextAction, Translate } from "$lib/webapp/types.js";
  import type { GiftView } from "$lib/webapp/gifts.svelte.js";
  import { openArrival } from "$lib/webapp/arrival.svelte";
  import { giftState as store } from "$lib/webapp/gifts.svelte.js";
  import LinkActions from "../bonuses/LinkActions.svelte";
  import { fitWords } from "../home/fitWords.js";
  import GiftObject from "./GiftObject.svelte";
  import { giftFacts, giftState, giftTerm, orderedGifts } from "./giftsView";

  // «The box» (a theme's view of the gifts): the gift as a thing, closed until it is opened.
  // The one something is to be done with stands large — one received, one to send — and the
  // others are short lines; all of them open in the window of the gifts.
  let {
    id,
    gifts,
    inTelegram = false,
    joined = false,
    copyText,
    language,
    t,
  }: {
    id?: string;
    gifts: readonly GiftView[];
    inTelegram?: boolean;
    /** The blocks touch each other: nothing may stand out of the card. */
    joined?: boolean;
    copyText: CopyTextAction;
    language: string;
    t: Translate;
  } = $props();

  /** The others in lines; a longer list is in the window. */
  const LINES = 3;
  const ICONS = { ready: Clock, activating: Clock, activated: CheckCircle2 } as const;
  const iconOf = ({ status }: GiftView) => ICONS[status as keyof typeof ICONS] ?? Ban;
  const toneOf = ({ status }: GiftView) =>
    status === "activated" ? "is-good" : status in ICONS ? "is-warn" : "is-bad";
  const nameOf = (gift: GiftView) => gift.tariff_title || t("wa_subscription_title");

  const ordered = $derived(orderedGifts(gifts));
  const received = $derived(Boolean(store.token));
  const pendingPaymentId = $derived(Number(store.pending?.payment_id || 0));
  /** A gift paid for a moment ago, its link not there yet. */
  const pending = $derived(
    Boolean(store.pending) &&
      !received &&
      !(pendingPaymentId && gifts.some((item) => item.payment_id === pendingPaymentId))
  );
  const main = $derived(received || pending ? null : (ordered[0] ?? null));
  const others = $derived(main ? ordered.slice(1) : ordered);
  const waits = $derived(!ordered.length && !received && !pending);
  const links = $derived.by(() => {
    const all = [
      { id: "webapp", url: main?.link ?? "" },
      { id: "telegram", url: main?.telegram_link ?? "" },
    ].filter(({ url }) => url);
    const shown = all.map((link) => ({ ...link, label: t(`wa_referral_link_${link.id}`) }));
    return inTelegram ? shown.reverse() : shown;
  });

  const buy = () => (store.purchaseRequested = true);
  function openWindow(incoming: boolean) {
    if (incoming) openArrival("gift");
    else store.open = true;
  }
  /** The gift the card tells of, unless it is of one received or being paid for. */
  const gift = $derived(received || pending ? null : main);
  const facts = $derived(gift ? giftFacts(gift, t, language) : []);
</script>

{#snippet large(title: string, hint: string)}
  <strong class={["gift-box-name", { "is-long": title.length > 14 }]}>{title}</strong>
  {#if hint}<span class="bonus-note">{hint}</span>{/if}
{/snippet}

<Card class="gift-box{joined ? ' is-joined' : ''}" {id}>
  <div
    class={["bonus-sheet", { "has-other": others.length === 1, "has-others": others.length > 1 }]}
    data-view="box"
    {@attach fitWords}
  >
    <GiftObject large open={main?.status === "activated"} off={main?.status === "revoked"} />
    <div class="gift-box-gift">
      <div class="gift-box-main">
        <div class="bonus-group gift-box-words" data-group="promise">
          {#if received}
            {@render large(t("wa_gift_received_title"), t("wa_gift_box_received_hint"))}
          {:else if pending}
            {@render large(t("wa_gift_payment_pending"), "")}
          {:else if main}
            {const Icon = $derived(iconOf(main))}
            <span class={["gift-box-state", toneOf(main)]}
              ><Icon size={15} />{giftState(main, t, language)}</span
            >
            {@render large(nameOf(main), "")}
            <span class="gift-box-term">{giftTerm(main, t, language)}</span>
          {:else if store.loading}
            <Skeleton variant="line" /><Skeleton variant="short" />
            <span class="sr-only" role="status">{t("wa_loading")}</span>
          {:else if store.error}
            <span class="bonus-note" role="alert">{t("wa_gift_load_failed")}</span>
          {:else}
            {@render large(t("wa_gift_buy_title"), store.enabled ? t("wa_gift_box_hint") : "")}
          {/if}
        </div>
        {#if facts.length}
          <div class="gift-box-inside" data-group="inside"><FactList items={facts} /></div>
        {/if}
      </div>
      {#if received}
        <div class="link-actions" data-group="action">
          <Button onclick={() => openWindow(true)}><Gift size={17} />{t("wa_gift_box_open")}</Button
          >
        </div>
      {:else if pending}
        <div class="link-actions" data-group="action">
          <Button variant="secondary" onclick={() => openWindow(false)}
            >{t("wa_gift_payment_reopen")}</Button
          >
        </div>
      {:else if main}
        {#if links.length}<LinkActions {links} about="gift" send {copyText} {t} />{/if}
      {:else if waits && store.error}
        <div class="link-actions" data-group="action">
          <Button variant="secondary" onclick={() => (store.revision += 1)}
            >{t("wa_gift_retry")}</Button
          >
        </div>
      {:else if waits && store.enabled && !store.loading}
        <div class="link-actions" data-group="action">
          <Button data-webapp-action="buy-gift" onclick={buy}
            ><Gift size={17} />{t("wa_gift_buy")}</Button
          >
        </div>
      {/if}
    </div>
    {#if gift && (gift.recipient_email || links.length)}
      <div class="bonus-group gift-box-to" data-group="to">
        {#if gift.recipient_email}
          <span class={["gift-box-mail", { "is-bad": gift.delivery_status === "failed" }]}>
            <Mail size={15} />
            <span
              >{gift.recipient_email}
              <span>{t(`wa_gift_delivery_${gift.delivery_status || "pending"}`)}</span></span
            >
          </span>
        {/if}
        {#if links.length}<span class="bonus-note">{t("wa_gift_box_private")}</span>{/if}
      </div>
    {/if}
    <!-- On a phone two more groups of the card, on a wide one a column of its own. -->
    <div class="gift-box-side">
      {#if others.length}
        <ul class="gift-box-others" data-group="others">
          {#each others.slice(0, LINES) as gift (gift.gift_id)}
            <li>
              <GiftObject open={gift.status === "activated"} off={toneOf(gift) === "is-bad"} />
              <span>
                <strong>{nameOf(gift)}, {giftTerm(gift, t, language)}</strong>
                <span class={["bonus-note", { "is-bad": toneOf(gift) === "is-bad" }]}
                  >{giftState(gift, t, language)}</span
                >
              </span>
            </li>
          {/each}
        </ul>
      {/if}
      {#if others.length > LINES || (!waits && store.enabled)}
        <div class="gift-box-foot" data-group="more">
          {#if !waits && store.enabled}
            <button class="bonus-link" type="button" data-webapp-action="buy-gift" onclick={buy}
              >{t("wa_gift_box_more")}<ArrowRight size={15} /></button
            >
          {/if}
          {#if others.length > LINES}
            <button class="bonus-link" type="button" onclick={() => openWindow(false)}
              >{t("wa_gift_box_all", { count: ordered.length })}</button
            >
          {/if}
        </div>
      {/if}
    </div>
  </div>
</Card>
