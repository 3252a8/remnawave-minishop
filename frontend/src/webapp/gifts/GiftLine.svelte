<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { Gift, Send } from "$components/ui/icons.js";
  import { openArrival } from "$lib/webapp/arrival.svelte";
  import { giftState as store, type GiftView } from "$lib/webapp/gifts.svelte.js";
  import { unitPluralBucket } from "$lib/webapp/plurals";
  import { shareLink } from "$lib/webapp/shareLink";
  import type { CopyTextAction, Translate } from "$lib/webapp/types.js";
  import GiftObject from "./GiftObject.svelte";
  import { giftTerm, orderedGifts } from "./giftsView";

  // «A line» (a theme's view of the gifts): one row whose words and button say what is to be
  // done now — open the one received, send the one that waits, give the first. The words open
  // the window with all the gifts.
  let {
    id,
    gifts,
    inTelegram = false,
    copyText,
    language,
    t,
  }: {
    id?: string;
    gifts: readonly GiftView[];
    inTelegram?: boolean;
    /** Every view of the gifts is told so; nothing of a line stands out of its card. */
    joined?: boolean;
    copyText: CopyTextAction;
    language: string;
    t: Translate;
  } = $props();

  const ready = $derived(orderedGifts(gifts).filter(({ status }) => status === "ready"));
  const opened = $derived(gifts.filter(({ status }) => status === "activated").length);
  const received = $derived(Boolean(store.token));
  const next = $derived(received ? null : (ready[0] ?? null));
  const link = $derived(
    (inTelegram ? next?.telegram_link || next?.link : next?.link || next?.telegram_link) || ""
  );
  const count = (key: string, value: number) =>
    t(`wa_gift_line_${key}_${unitPluralBucket(value, language)}`, { count: value });
  const title = $derived.by(() => {
    if (received) return t("wa_gift_received_title");
    if (store.pending) return t("wa_gift_payment_pending");
    if (ready.length > 1) return count("waiting", ready.length);
    if (next) return t("wa_gift_line_ready");
    return t(gifts.length ? "wa_gift_my_gifts" : "wa_gift_buy_title");
  });
  const note = $derived.by(() => {
    if (received || store.pending) return "";
    if (next)
      return `${next.tariff_title || t("wa_subscription_title")}, ${giftTerm(next, t, language)}`;
    if (opened) return count("opened", opened);
    if (store.error) return t("wa_gift_load_failed");
    return gifts.length || !store.enabled ? "" : t("wa_gift_line_hint");
  });
  function openWindow(incoming: boolean) {
    if (incoming) openArrival("gift");
    else store.open = true;
  }
</script>

<Card class="gift-line" {id}>
  <div class="bonus-sheet" data-view="line">
    <GiftObject open={!next && !received && opened > 0} />
    <button class="gift-line-words" type="button" onclick={() => openWindow(received)}>
      <strong>{title}</strong>
      {#if note}<span class="bonus-note">{note}</span>{/if}
    </button>
    {#if received}
      <Button onclick={() => openWindow(true)}>{t("wa_gift_box_open_short")}</Button>
    {:else if link}
      <Button
        variant="secondary"
        class="is-soft"
        data-webapp-action="share-gift-link"
        onclick={() => shareLink(link, (url) => copyText(url, t("wa_link_copied")))}
        ><Send size={17} /><span>{t("wa_gift_box_send")}</span></Button
      >
    {:else if store.enabled}
      <Button
        variant="secondary"
        data-webapp-action="buy-gift"
        onclick={() => (store.purchaseRequested = true)}
        ><Gift size={17} /><span>{t("wa_gift_buy")}</span></Button
      >
    {/if}
  </div>
</Card>
