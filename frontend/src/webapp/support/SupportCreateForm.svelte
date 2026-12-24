<script lang="ts">
  import { slide } from "svelte/transition";
  import { prefersReducedMotion } from "svelte/motion";
  import { FileText, X } from "$components/ui/icons.js";
  import { Button, Input, Skeleton } from "$components/ui/index.js";
  import SupportTicketFields from "$components/patterns/webapp/SupportTicketFields.svelte";
  import type TicketComposerComponent from "$components/patterns/webapp/TicketComposer.svelte";
  import { getSupportStore } from "$lib/webapp/context.js";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import { webappRichTextLabels } from "$lib/webapp/richTextLabels.js";
  import type { HelpArticle, SupportHelp } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpArticleRows from "./HelpArticleRows.svelte";

  let {
    composer,
    t,
    subject = $bindable(""),
    category = $bindable("other"),
    paymentId = $bindable(""),
    body = $bindable(""),
    images = $bindable([]),
    categories,
    maxSubjectLength,
    maxBodyLength,
    help = null,
    article = null,
    suggestions = [],
    onsend,
    onopenarticle,
    ondetach,
  }: {
    /** The message editor, fetched apart from the ticket list it is not part of. */
    composer: LazyScreen<typeof TicketComposerComponent>;
    t: Translate;
    subject?: string;
    category?: string;
    paymentId?: string;
    body?: string;
    images?: File[];
    categories: { value: string; label: string }[];
    maxSubjectLength: number;
    maxBodyLength: number;
    help?: SupportHelp | null;
    /** The article the ticket will name. */
    article?: HelpArticle | null;
    suggestions?: HelpArticle[];
    onsend: () => void | Promise<void>;
    onopenarticle: (article: HelpArticle) => void;
    ondetach: () => void;
  } = $props();

  const supportStore = getSupportStore();
  const creating = $derived(supportStore.creating);
  const editorLabels = $derived(webappRichTextLabels(t));
  const unfold = $derived({ duration: prefersReducedMotion.current ? 0 : 160 });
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
</script>

<div class="support-create-panel">
  <div class="support-create-panel-inner">
    <div class="support-create-details">
      {#if article}
        <div class="support-create-article" data-help-note>
          <FileText size={18} aria-hidden="true" />
          <span>{t("wa_help_ticket_note")}</span>
          <button
            type="button"
            aria-label={t("wa_help_ticket_note_remove")}
            title={t("wa_help_ticket_note_remove")}
            onclick={ondetach}
          >
            <X size={17} aria-hidden="true" />
          </button>
        </div>
      {/if}
      <label class="support-field">
        <span>{t("wa_support_subject")}</span>
        <Input
          class="input"
          bind:value={subject}
          maxlength={maxSubjectLength}
          placeholder={t("wa_support_subject_placeholder")}
        />
      </label>
      {#if help && suggestions.length}
        <div class="support-create-suggestions" data-help-suggestions transition:slide={unfold}>
          <span>{t("wa_help_suggestions")}</span>
          <HelpArticleRows articles={suggestions} {help} onopen={onopenarticle} />
        </div>
      {/if}
      <SupportTicketFields
        {categories}
        bind:category
        bind:paymentId
        disabled={creating}
        {t}
        loadPayments={supportStore.loadPaymentOptions}
      />
    </div>

    <div class="support-field support-create-message-field">
      <span>{t("wa_support_message")}</span>
      {#if composer.component}
        {const TicketComposer = $derived(composer.component)}
        <TicketComposer
          bind:value={body}
          bind:images
          labels={editorLabels}
          {imageLabels}
          placeholder={t("wa_support_message_placeholder")}
          sendLabel={creating ? t("wa_support_creating") : t("wa_support_create")}
          showSendLabel
          fillAvailable
          sending={creating}
          sendDisabled={!subject.trim()}
          maxLength={maxBodyLength}
          onSend={onsend}
        />
      {:else if composer.failed}
        <div class="support-composer-placeholder support-composer-failed" role="alert">
          <span>{t("wa_screen_load_failed")}</span>
          <Button onclick={composer.load}>{t("wa_retry")}</Button>
        </div>
      {:else}
        <Skeleton class="support-composer-placeholder" />
      {/if}
    </div>
  </div>
</div>

<style>
  .support-create-message-field {
    min-height: 0;
    grid-template-rows: auto minmax(0, 1fr);
  }

  :global(.support-composer-placeholder) {
    display: block;
    min-height: 160px;
    height: 100%;
    border-radius: 12px;
  }

  .support-composer-failed {
    display: flex;
    flex-direction: column;
    gap: 12px;
    align-items: center;
    justify-content: center;
    color: var(--muted);
    font-size: 13px;
  }

  .support-create-details {
    display: grid;
    gap: 14px;
    min-height: 0;
    max-height: 40dvh;
    overflow-y: auto;
  }

  .support-create-article {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 4px 4px 12px;
    border: 1px solid color-mix(in srgb, var(--accent) 28%, transparent);
    border-radius: var(--radius-inner);
    background: color-mix(in srgb, var(--accent) 8%, transparent);
    font-size: 13px;
    line-height: 1.35;
  }

  .support-create-article > :global(svg) {
    flex: none;
    color: var(--accent-readable, var(--accent));
  }

  .support-create-article > span {
    flex: 1;
    min-width: 0;
  }

  .support-create-article button {
    display: grid;
    flex: none;
    width: 44px;
    height: 44px;
    place-items: center;
    padding: 0;
    border: 0;
    border-radius: var(--radius-inner);
    background: transparent;
    color: var(--muted);
    cursor: pointer;
  }

  .support-create-article button:hover {
    color: var(--text);
  }

  .support-create-article button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -4px;
  }

  .support-create-suggestions {
    display: grid;
    gap: 6px;
    min-width: 0;
  }

  .support-create-suggestions > span {
    color: var(--muted);
    font-size: 13px;
  }
</style>
