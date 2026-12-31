<script lang="ts">
  import BrandMark from "$lib/webapp/BrandMark.svelte";
  import AvatarImage from "./AvatarImage.svelte";
  import TicketMessageImage from "./TicketMessageImage.svelte";
  import {
    Check,
    CheckCheck,
    LifeBuoy,
    Lock,
    MessageSquare,
    UserRound,
  } from "$components/ui/icons.js";
  import { messageDisplayHtml } from "$lib/richtext/telegramHtml";
  import { customEmojiPreviews } from "$lib/richtext/customEmojiPreview";
  import type { CustomEmojiMediaLoader } from "$lib/richtext/types";
  import EmojiGlyph from "$lib/telegramEmoji/EmojiGlyph.svelte";
  import { formatTicketTime } from "$lib/ticketTime";

  import type { TicketMessageButtonLike } from "./types.js";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type ImageViewerLabels = {
    open: string;
    title: string;
    close: string;
    zoomIn: string;
    zoomOut: string;
    reset: string;
  };
  type Props = {
    role?: string;
    body?: string;
    bodyFormat?: string;
    imageUrls?: string[];
    loadImage?: (url: string) => Promise<Blob>;
    loadCustomEmojiMedia?: CustomEmojiMediaLoader;
    buttons?: TicketMessageButtonLike[];
    createdAt?: string;
    locale?: string;
    isInternalNote?: boolean;
    perspective?: "admin" | "user";
    userAvatarUrl?: string;
    userAvatarFallbackUrl?: string;
    userInitials?: string;
    authorName?: string;
    /** Admin conversation: the photo and the name of the user lead to the user card. */
    onopenuser?: () => void;
    openUserLabel?: string;
    readByUserAt?: string | null;
    readByAdminAt?: string | null;
    supportBrand?: Record<string, unknown>;
    imageViewerLabels?: ImageViewerLabels;
    t?: TranslateFn;
  };

  let {
    role = "user",
    body = "",
    bodyFormat = "text",
    imageUrls = [],
    loadImage = undefined,
    loadCustomEmojiMedia = undefined,
    buttons = [],
    createdAt = "",
    locale = "ru",
    isInternalNote = false,
    perspective = "user",
    userAvatarUrl = "",
    userAvatarFallbackUrl = "",
    userInitials = "",
    authorName = "",
    onopenuser = undefined,
    openUserLabel = "",
    readByUserAt = null,
    readByAdminAt = null,
    supportBrand = {},
    imageViewerLabels = {
      open: "Open image",
      title: "Image",
      close: "Close image",
      zoomIn: "Zoom in",
      zoomOut: "Zoom out",
      reset: "Reset zoom",
    },
    t = (key, _params = {}, fallback = "") => fallback || key,
  }: Props = $props();

  const messageRole = $derived(role || "system");
  const serviceMessage = $derived(isInternalNote || messageRole === "system");
  const outgoing = $derived(
    (perspective === "admin" && (["admin", "connector"].includes(messageRole) || serviceMessage)) ||
      (!serviceMessage && perspective !== "admin" && messageRole === "user")
  );
  const roleLabel = $derived(
    isInternalNote
      ? [authorName, t("wa_support_internal_note", {}, "Internal note")].filter(Boolean).join(" / ")
      : authorName || t(`wa_support_role_${messageRole}`, {}, messageRole)
  );
  const timeLabel = $derived(formatTicketTime(createdAt, locale));
  // Built from the parsed structure, never from the raw string: only the tags
  // the whitelist knows can reach the DOM, and bare URLs become tappable.
  const bodyHtml = $derived(
    messageDisplayHtml(body, bodyFormat, { customEmoji: Boolean(loadCustomEmojiMedia) })
  );
  const messageButtons = $derived((buttons || []).filter((button) => button?.label && button?.url));
  const showSupportAvatar = $derived(
    !isInternalNote && ["admin", "connector"].includes(messageRole)
  );
  const showUserAvatar = $derived(!isInternalNote && messageRole === "user");
  const showReceipt = $derived(outgoing && !serviceMessage);
  const messageRead = $derived(
    messageRole === "user" ? Boolean(readByAdminAt) : Boolean(readByUserAt)
  );
  const receiptLabel = $derived(
    t(messageRead ? "wa_support_message_read" : "wa_support_message_sent")
  );
</script>

<article
  class={[
    `ticket-message-row ticket-message-row--${messageRole}`.trim(),
    {
      "ticket-message-row--outgoing": outgoing,
      "ticket-message-row--incoming": !outgoing,
      "ticket-message-row--internal": isInternalNote,
    },
  ]}
>
  {#snippet userAvatar()}
    <AvatarImage src={userAvatarUrl} fallbackSrc={userAvatarFallbackUrl}>
      {#snippet placeholder()}
        {#if userInitials}
          <strong>{userInitials}</strong>
        {:else}
          <UserRound size={15} />
        {/if}
      {/snippet}
    </AvatarImage>
  {/snippet}
  {#if showUserAvatar && onopenuser}
    <!-- Out of the tab order: the person in the ticket details is the keyboard way to the card,
         and a long conversation would put a stop on every message before the reply field. -->
    <button
      type="button"
      class="ticket-message-avatar open-user"
      tabindex="-1"
      title={openUserLabel || undefined}
      aria-label={openUserLabel || roleLabel}
      onclick={onopenuser}>{@render userAvatar()}</button
    >
  {:else}
    <span class="ticket-message-avatar" aria-hidden="true">
      {#if isInternalNote}
        <Lock size={15} />
      {:else if showSupportAvatar}
        <BrandMark brand={supportBrand} size="sm" />
      {:else if showUserAvatar}
        {@render userAvatar()}
      {:else if messageRole === "admin"}
        <LifeBuoy size={15} />
      {:else}
        <MessageSquare size={15} />
      {/if}
    </span>
  {/if}

  <div class="ticket-message-content">
    <div class="ticket-message-meta">
      {#if showUserAvatar && onopenuser}
        <button
          type="button"
          class="ticket-message-author open-user"
          tabindex="-1"
          title={openUserLabel || undefined}
          onclick={onopenuser}>{roleLabel}</button
        >
      {:else}
        <span class="ticket-message-author">{roleLabel}</span>
      {/if}
      {#if timeLabel}
        <time datetime={createdAt}>{timeLabel}</time>
      {/if}
      {#if showReceipt}
        <span
          class={["ticket-message-receipt", { "ticket-message-receipt--read": messageRead }]}
          title={receiptLabel}
          aria-label={receiptLabel}
        >
          {#if messageRead}<CheckCheck size={15} />{:else}<Check size={15} />{/if}
        </span>
      {/if}
    </div>

    <div class="ticket-message-bubble">
      {#if imageUrls.length}
        <div class={["ticket-message-images", { "is-gallery": imageUrls.length > 1 }]}>
          {#each imageUrls as imageUrl (imageUrl)}
            <TicketMessageImage {imageUrl} {loadImage} {imageViewerLabels} {t} />
          {/each}
        </div>
      {/if}
      {#if bodyHtml}
        <div
          class="ticket-message-text"
          {@attach customEmojiPreviews(bodyHtml, loadCustomEmojiMedia)}
        >
          <!-- Rendered from the safe parsed whitelist, never the stored HTML source. -->
          <!-- eslint-disable-next-line svelte/no-at-html-tags -->
          {@html bodyHtml}
        </div>
      {/if}
      {#if messageButtons.length}
        <div class="ticket-message-buttons">
          {#each messageButtons as button, index (`${index}:${button.url}`)}
            <a
              class="ticket-message-button"
              href={button.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {#if button.icon_emoji || button.icon_custom_emoji_id}
                <span class="ticket-button-icon">
                  <EmojiGlyph
                    fallback={button.icon_emoji || "◻️"}
                    customEmojiId={button.icon_custom_emoji_id}
                    {loadCustomEmojiMedia}
                    size={20}
                  />
                </span>
              {/if}
              {button.label}
            </a>
          {/each}
        </div>
      {/if}
    </div>
  </div>
</article>

<style>
  .open-user {
    padding: 0;
    cursor: pointer;
    font-family: inherit;
  }

  .ticket-message-author.open-user {
    border: 0;
    background: transparent;
    font-size: inherit;
    line-height: inherit;
    text-align: left;
  }

  .ticket-message-author.open-user:hover {
    text-decoration: underline;
  }

  .ticket-message-images {
    margin-bottom: 6px;
  }

  .ticket-message-images:last-child {
    margin-bottom: 0;
  }

  .ticket-message-images.is-gallery {
    width: min(360px, 58vw);
    max-width: 100%;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--role-space-1, 4px);
  }

  .is-gallery :global(.ticket-message-image-trigger) {
    width: 100%;
    margin: 0;
  }

  .is-gallery :global(.ticket-message-image) {
    width: 100%;
    aspect-ratio: 4 / 3;
    object-fit: cover;
  }

  .ticket-button-icon {
    display: inline-flex;
    margin-inline-end: 4px;
    vertical-align: middle;
  }
</style>
