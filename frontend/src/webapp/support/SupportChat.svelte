<script lang="ts">
  import { onDestroy, onMount, untrack } from "svelte";
  import Card from "$components/ui/card.svelte";
  import { Button, ScrollArea, Skeleton } from "$components/ui/index.js";
  import { CheckCircle2, X } from "$components/ui/icons.js";
  import type TicketComposerComponent from "$components/patterns/webapp/TicketComposer.svelte";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import TicketStatusBadge from "$components/patterns/webapp/TicketStatusBadge.svelte";
  import { TicketMessageBubble, TypingIndicator } from "$components/patterns/webapp/index.js";
  import { followTicketMessages } from "$lib/followTicketMessages";
  import { supportMessageImageUrls } from "$lib/messageImage";
  import type { CustomEmojiMediaLoader } from "$lib/richtext/types";
  import { getSupportStore } from "$lib/webapp/context";
  import { webappRichTextLabels } from "$lib/webapp/richTextLabels.js";
  import {
    clearSupportDraft,
    readSupportDraft,
    supportDraftScope,
    writeSupportDraft,
  } from "$lib/webapp/supportDrafts.js";
  import { wireTextLength } from "$lib/richtext/telegramHtml";
  import type { BrandConfig, Translate, UserProfile } from "$lib/webapp/types.js";

  // The conversation as a block of «Support» (a theme's `chat`, layout.support): the opened
  // request, or the latest one opened after the screen is drawn — its messages and the
  // field to answer in, without leaving the list. Nothing when there is no request yet.
  let {
    composer,
    locale,
    maxBodyLength,
    user,
    brand,
    userAvatarUrl,
    userAvatarFallbackUrl,
    userInitials,
    t,
  }: {
    /** The message editor: it follows the list, which opens without it (SupportScreen). */
    composer: LazyScreen<typeof TicketComposerComponent>;
    locale: string;
    maxBodyLength: number;
    user: UserProfile;
    brand: BrandConfig;
    userAvatarUrl: string;
    userAvatarFallbackUrl: string;
    userInitials: string;
    t: Translate;
  } = $props();

  type Message = (typeof supportStore.messages)[number];

  const supportStore = getSupportStore();
  const ticket = $derived(supportStore.openedTicket);
  const ticketId = $derived(String(supportStore.openedTicketId || ""));
  const closed = $derived(ticket?.status === "resolved" || ticket?.status === "closed");
  const draftScope = $derived(supportDraftScope(user));
  const labels = $derived(webappRichTextLabels(t));
  const imageLabels = $derived({
    drop: t("wa_message_image_drop"),
    choose: t("wa_message_image_choose"),
    upload: t("wa_message_image_upload"),
    remove: t("wa_message_image_remove"),
    hint: t("wa_message_image_hint"),
    invalidType: t("wa_message_image_invalid_type"),
    tooLarge: t("wa_message_image_too_large"),
    previewAlt: t("wa_message_image_preview_alt"),
    tooMany: t("wa_support_images_too_many"),
    totalTooLarge: t("wa_support_images_too_large"),
  });
  const imageViewerLabels = $derived({
    open: t("wa_image_viewer_open"),
    title: t("wa_image_viewer_title"),
    close: t("wa_image_viewer_close"),
    zoomIn: t("wa_image_viewer_zoom_in"),
    zoomOut: t("wa_image_viewer_zoom_out"),
    reset: t("wa_image_viewer_reset"),
  });
  const loadCustomEmojiMedia: CustomEmojiMediaLoader = (id, signal) =>
    supportStore.loadCustomEmojiMedia(ticketId, id, signal);

  let reply = $state("");
  let replyImages = $state<File[]>([]);
  /** The pictures put to the other requests and not sent: the words have their drafts. */
  const pictures = new Map<string, File[]>();
  let draftKey = $state("");
  let scrollEl = $state<HTMLElement | null>(null);
  let card = $state<HTMLElement | null>(null);
  // The latest request opens once, after the screen is drawn: closing it keeps it closed.
  // The one it opened by itself closes when the block goes (another screen, another theme).
  let autoOpened = false;
  let autoId = 0;
  onDestroy(() => {
    if (autoId && supportStore.openedTicketId === autoId)
      supportStore.closeTicketView({ skipPush: true });
  });
  let painted = $state(false);

  onMount(() => {
    let frame = 0;
    const timer = setTimeout(() => {
      frame = requestAnimationFrame(() => (painted = true));
    }, 0);
    return () => {
      clearTimeout(timer);
      cancelAnimationFrame(frame);
    };
  });

  // The list comes after the first paint too: the latest request opens when both are there.
  $effect(() => {
    if (!painted || autoOpened || supportStore.openedTicketId) return;
    if (!supportStore.loadedFilter) return;
    const latest = supportStore.tickets.find((item) => item.ticket_id);
    if (!latest?.ticket_id) return;
    autoOpened = true;
    autoId = Number(latest.ticket_id);
    void supportStore.openTicket(latest.ticket_id, { skipPush: true });
  });

  $effect.pre(() => {
    const key = ticketId ? `${draftScope}:${ticketId}` : "";
    if (!key || key === draftKey) return;
    const draft = readSupportDraft("reply", draftScope, ticketId);
    reply = typeof draft?.body === "string" ? draft.body : "";
    if (draftKey)
      pictures.set(
        draftKey,
        untrack(() => replyImages)
      );
    replyImages = pictures.get(key) ?? [];
    draftKey = key;
  });

  $effect(() => {
    if (!ticketId || closed || draftKey !== `${draftScope}:${ticketId}`) return;
    const body = String(reply || "");
    if (wireTextLength(body, "html")) writeSupportDraft("reply", draftScope, ticketId, { body });
    else clearSupportDraft("reply", draftScope, ticketId);
  });

  $effect(() => {
    const viewport = scrollEl;
    if (!viewport || !ticketId) return;
    return followTicketMessages(viewport);
  });

  // A request opened from the list comes into sight.
  let shownId = "";
  $effect(() => {
    if (!ticketId || ticketId === shownId) return;
    const first = !shownId;
    shownId = ticketId;
    if (!first) card?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });

  async function send(body: string, images: File[]) {
    const current = ticketId;
    const sent = await supportStore.sendReply(body, images);
    if (!sent) return;
    if (current) clearSupportDraft("reply", draftScope, current);
    pictures.delete(`${draftScope}:${current}`);
    if (ticketId !== current) return;
    reply = "";
    replyImages = [];
  }

  function authorName(message: Message): string {
    if (message.author_role === "user") return t("wa_support_role_user");
    if (["admin", "connector"].includes(String(message.author_role || "")))
      return t("wa_support_role_admin");
    return String(message.author_label || message.author_name || "");
  }
</script>

{#if supportStore.openedTicketId}
  <div class="support-chat" bind:this={card} data-part="support.chat">
    <Card class="support-chat-card">
      <header class="support-chat-header">
        <div class="ticket-detail-title">
          {#if ticket}
            <h2 title={String(ticket.subject || "")}>{ticket.subject}</h2>
            <div class="support-chat-meta">
              <small>{t("wa_support_ticket_number", { id: ticket.ticket_id })}</small>
              <TicketStatusBadge status={String(ticket.status || "")} {t} />
            </div>
          {:else}
            <Skeleton variant="title" width="60%" />
          {/if}
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={t("wa_close")}
          title={t("wa_close")}
          onclick={() => supportStore.closeTicketView()}
        >
          <X size={16} />
        </Button>
      </header>
      <ScrollArea
        bind:element={scrollEl}
        maxHeight="none"
        class="support-message-scroll support-chat-scroll scroll-area--mono"
      >
        <div class="ticket-message-list">
          {#each supportStore.messages as message, index (`${ticketId}:${message.message_id ?? index}`)}
            <TicketMessageBubble
              {locale}
              role={message.author_role}
              body={message.body}
              bodyFormat={message.body_format}
              imageUrls={supportMessageImageUrls(message)}
              loadImage={supportStore.loadImage}
              {loadCustomEmojiMedia}
              buttons={message.buttons}
              createdAt={message.created_at}
              isInternalNote={message.is_internal_note}
              supportBrand={brand}
              {imageViewerLabels}
              {userAvatarUrl}
              {userAvatarFallbackUrl}
              {userInitials}
              authorName={authorName(message)}
              readByUserAt={message.read_by_user_at}
              readByAdminAt={message.read_by_admin_at}
              {t}
            />
          {:else}
            {#if !supportStore.detailLoading}
              <div class="support-messages-empty">{t("wa_support_no_messages")}</div>
            {/if}
          {/each}
        </div>
      </ScrollArea>
      {#if supportStore.peerTyping && !closed}
        <TypingIndicator label={t("wa_support_admin_typing")} />
      {/if}
      {#if closed}
        <div class="support-closed-notice" role="status">
          <CheckCircle2 size={18} />
          <span>{t("wa_support_closed_hint")}</span>
        </div>
      {:else if ticket}
        {#if composer.component}
          {const TicketComposer = $derived(composer.component)}
          <TicketComposer
            bind:value={reply}
            bind:images={replyImages}
            {labels}
            {imageLabels}
            maxLength={maxBodyLength}
            sending={supportStore.sending}
            placeholder={t("wa_support_reply_placeholder")}
            sendLabel={t("wa_support_send")}
            onSend={send}
            onTyping={supportStore.notifyTyping}
          />
        {:else if composer.failed}
          <div class="support-chat-composer-failed" role="alert">
            <span>{t("wa_screen_load_failed")}</span>
            <Button onclick={composer.load}>{t("wa_retry")}</Button>
          </div>
        {:else}
          <Skeleton class="support-chat-composer-placeholder" />
        {/if}
      {/if}
    </Card>
  </div>
{/if}

<style>
  .support-chat {
    min-width: 0;
  }
  :global(.support-chat-composer-placeholder) {
    display: block;
    height: 52px;
    border-radius: var(--role-radius-control, 12px);
  }
  .support-chat-composer-failed {
    display: flex;
    flex-wrap: wrap;
    gap: var(--role-space-3, 12px);
    align-items: center;
    justify-content: space-between;
    color: var(--muted);
    font-size: 13px;
  }
  :global(.card.support-chat-card) {
    display: grid;
    gap: var(--role-space-3, 12px);
    min-width: 0;
  }
  .support-chat-header {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: start;
    gap: var(--role-space-2, 8px);
  }
  .support-chat-header h2 {
    margin: 0;
    overflow: hidden;
    font-size: 16px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .support-chat-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--role-space-1, 4px) var(--role-space-2, 8px);
    margin-top: var(--role-space-2, 8px);
  }
  :global(.support-chat-scroll) {
    height: min(52dvh, 460px);
  }
</style>
