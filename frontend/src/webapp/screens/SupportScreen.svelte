<script lang="ts">
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import { getSupportStore } from "$lib/webapp/context";
  import { onDestroy, onMount, tick } from "svelte";
  import { observeVisualViewport } from "$lib/visualViewport";
  import { fade } from "svelte/transition";
  import { ArrowLeft, LifeBuoy, MessageSquarePlus } from "$components/ui/icons.js";
  import Card from "$components/ui/card.svelte";
  import { Button, Input, ScrollArea, Skeleton } from "$components/ui/index.js";
  import { isSupportCreatePath, withRoutePrefix } from "$lib/webapp/routes.js";
  import { webappRichTextLabels } from "$lib/webapp/richTextLabels.js";
  import { TicketCard } from "$components/patterns/webapp/index.js";
  import type TicketComposerComponent from "$components/patterns/webapp/TicketComposer.svelte";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import SupportTicketFields from "$components/patterns/webapp/SupportTicketFields.svelte";
  import type { PostPayload } from "$lib/webapp/publicApi";
  import { Tabs } from "$components/ui/primitives.js";
  import {
    clearSupportDraft,
    readSupportDraft,
    supportDraftScope,
    writeSupportDraft,
  } from "$lib/webapp/supportDrafts.js";
  import type { SupportTicketCounts } from "$lib/webapp/supportListHint.js";
  import {
    expectedTicketCount,
    readSupportCountsHint,
    writeSupportCountsHint,
  } from "$lib/webapp/supportListHint.js";
  import type { SupportListRevealState } from "$lib/webapp/supportListReveal.js";
  import { createSupportListReveal } from "$lib/webapp/supportListReveal.js";
  import { supportCategoryOptions } from "$lib/webapp/supportCategories.js";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type TicketRecord = Record<string, unknown> & { ticket_id?: number };
  type DraftPayload = {
    category: NonNullable<PostPayload<"/api/support/tickets">["category"]>;
    paymentId: string;
    body: string;
    maxSubjectLength: number;
    open: boolean;
    subject: string;
  };

  let {
    composer,
    t = (key) => key,
    locale = "ru",
    maxSubjectLength = 160,
    maxBodyLength = 4000,
    user = {},
    routePrefix = "",
  }: {
    /** The message editor, fetched apart from the ticket list it is not part of. */
    composer: LazyScreen<typeof TicketComposerComponent>;
    t?: Translate;
    locale?: string;
    maxSubjectLength?: number;
    maxBodyLength?: number;
    user?: Record<string, unknown>;
    routePrefix?: string;
  } = $props();

  const supportStore = getSupportStore();
  let subject = $state("");
  let category = $state<DraftPayload["category"]>("other");
  let paymentId = $state("");
  let body = $state("");
  let images = $state<File[]>([]);
  let createOpen = $state(false);
  let viewportHeight = $state("100dvh");
  let viewportTop = $state("0px");
  let compactViewport = $state(false);
  let createHeading = $state<HTMLHeadingElement | null>(null);
  let loadedCreateDraftScope = $state("");
  let countsHint = $state<SupportTicketCounts | null>(null);
  let loadedCountsHintScope = $state("");
  let listReveal = $state<SupportListRevealState>({ phase: "pending", skeletonCount: 0 });
  let persistedCountsKey = "";
  const revealController = createSupportListReveal({ onChange: (next) => (listReveal = next) });

  const tickets = $derived(supportStore.tickets);
  const creating = $derived(supportStore.creating);
  const categories = $derived(supportCategoryOptions(supportStore.pluginCategories, t));
  const selectedCategory = $derived(
    categories.some((option) => option.value === category) ? category : "other"
  );
  const statusFilter = $derived(supportStore.statusFilter);
  const counts = $derived(supportStore.counts);
  const activeFilter = $derived(statusFilter || "all");
  // The store keeps the previous tab's tickets until the new request lands; they are not an answer
  // for the tab the user is looking at now.
  const listResolved = $derived(supportStore.loadedFilter === activeFilter);
  const visibleTickets = $derived(listResolved ? tickets : []);
  // Live counts beat the cached ones the moment a list response has landed in this session.
  const expectedCount = $derived(
    expectedTicketCount(supportStore.loadedFilter ? counts : countsHint, activeFilter)
  );
  const statusTabs = $derived([
    {
      value: "active",
      label: t("wa_support_filter_active", {}, "Open"),
      count: counts?.active || 0,
    },
    {
      value: "closed",
      label: t("wa_support_filter_history", {}, "History"),
      count: counts?.closed || 0,
    },
  ]);
  const emptyState = $derived(
    activeFilter === "closed"
      ? {
          title: t("wa_support_no_history_tickets", {}, "No ticket history"),
          hint: t(
            "wa_support_history_empty_hint",
            {},
            "Resolved and closed requests will appear here."
          ),
        }
      : {
          title: t("wa_support_no_open_tickets", {}, "No open requests"),
          hint: t("wa_support_empty_hint"),
        }
  );
  const draftScope = $derived(supportDraftScope(user));
  const editorLabels = $derived(webappRichTextLabels(t));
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
  // A stored draft is markup, so it cannot be cut at the message limit without
  // splitting a tag. The message limit is enforced on the visible text below;
  // this only keeps a runaway draft out of local storage.
  const DRAFT_BODY_STORAGE_CAP = 32_000;

  $effect.pre(() => {
    if (!draftScope || draftScope === loadedCreateDraftScope) return;
    loadCreateDraft(draftScope);
  });

  $effect.pre(() => {
    if (!draftScope || draftScope === loadedCountsHintScope) return;
    countsHint = readSupportCountsHint(draftScope);
    loadedCountsHintScope = draftScope;
  });

  $effect.pre(() => {
    listReveal = revealController.sync({ expectedCount, resolved: listResolved });
  });

  $effect(() => {
    if (!draftScope || !supportStore.loadedFilter) return;
    const key = `${draftScope}:${JSON.stringify(counts)}`;
    if (key === persistedCountsKey) return;
    persistedCountsKey = key;
    writeSupportCountsHint(draftScope, counts);
  });

  $effect(() => {
    if (!draftScope || draftScope !== loadedCreateDraftScope) return;
    persistCreateDraft(draftScope, {
      subject,
      category,
      paymentId,
      body,
      open: createOpen,
      maxSubjectLength,
    });
  });

  onMount(() => {
    const stopViewport = observeVisualViewport(({ height, top }) => {
      viewportHeight = `${height}px`;
      viewportTop = `${top}px`;
      compactViewport = height <= 600;
    });
    const syncCreateRoute = () => {
      createOpen = isSupportCreatePath(window.location.pathname, routePrefix);
    };
    syncCreateRoute();
    window.addEventListener("popstate", syncCreateRoute);
    supportStore.loadList();
    return () => {
      stopViewport();
      window.removeEventListener("popstate", syncCreateRoute);
    };
  });

  onDestroy(() => revealController.destroy());

  $effect(() => {
    if (createOpen) composer.load();
  });

  onMount(() => {
    if (typeof window.requestIdleCallback === "function") {
      const idle = window.requestIdleCallback(composer.load, { timeout: 2000 });
      return () => window.cancelIdleCallback(idle);
    }
    const timer = window.setTimeout(composer.load, 300);
    return () => window.clearTimeout(timer);
  });

  async function openCreatePage() {
    createOpen = true;
    const target = withRoutePrefix("/support/new", routePrefix);
    if (window.location.protocol !== "file:" && window.location.pathname !== target) {
      window.history.pushState(
        { minishopSupportCreate: true },
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
    await tick();
    createHeading?.focus();
    window.scrollTo(0, 0);
  }

  function closeCreatePage() {
    if (window.history.state?.minishopSupportCreate === true) {
      window.history.back();
      return;
    }
    createOpen = false;
    const target = withRoutePrefix("/support", routePrefix);
    if (window.location.protocol !== "file:" && window.location.pathname !== target) {
      window.history.pushState(
        null,
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
    window.scrollTo(0, 0);
  }

  async function createTicket() {
    const currentDraftScope = draftScope;
    const ticket = await supportStore.createTicket(
      {
        subject,
        body,
        body_format: "html",
        category: selectedCategory,
        payment_id: selectedCategory === "billing" && paymentId ? Number(paymentId) : null,
        priority: "normal",
      },
      images
    );
    if (ticket) {
      clearSupportDraft("new", currentDraftScope);
      subject = "";
      category = "other";
      paymentId = "";
      body = "";
      images = [];
      createOpen = false;
    }
  }

  function loadCreateDraft(scope: string) {
    const draft = readSupportDraft("new", scope);
    subject = typeof draft?.subject === "string" ? draft.subject.slice(0, maxSubjectLength) : "";
    category = typeof draft?.category === "string" ? draft.category : "other";
    paymentId = typeof draft?.paymentId === "string" ? draft.paymentId : "";
    body = typeof draft?.body === "string" ? draft.body.slice(0, DRAFT_BODY_STORAGE_CAP) : "";
    loadedCreateDraftScope = scope;
  }

  function persistCreateDraft(scope: string, draft: DraftPayload) {
    const draftSubject = String(draft.subject || "").slice(0, draft.maxSubjectLength);
    const draftBody = String(draft.body || "").slice(0, DRAFT_BODY_STORAGE_CAP);
    const hasDraft = Boolean(draftSubject.trim()) || Boolean(draftBody.trim());

    if (!hasDraft) {
      clearSupportDraft("new", scope);
      return;
    }

    writeSupportDraft("new", scope, "new", {
      subject: draftSubject,
      category: draft.category,
      paymentId: draft.paymentId,
      body: draftBody,
      open: draft.open || Boolean(draftSubject.trim() || draftBody.trim()),
    });
  }
</script>

<main
  class={[
    "content with-nav support-screen",
    {
      "support-screen--create": createOpen,
      "support-screen--compact": createOpen && compactViewport,
    },
  ]}
  style={`--support-create-viewport-height:${viewportHeight};--support-create-viewport-top:${viewportTop}`}
>
  <Card class={createOpen ? "support-overview-card support-create-card" : "support-overview-card"}>
    {#if createOpen}
      <header class="support-create-header">
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("wa_back")}
          title={t("wa_back")}
          onclick={closeCreatePage}
        >
          <ArrowLeft size={20} />
        </Button>
        <h1 bind:this={createHeading} tabindex="-1">{t("wa_support_new_ticket")}</h1>
      </header>
    {:else}
      <ScreenHeading title={t("wa_support_title")} stackActions>
        {#snippet icon()}<LifeBuoy />{/snippet}
        {#snippet actions()}
          <Button class="support-new-ticket-button" onclick={openCreatePage}>
            <MessageSquarePlus size={16} aria-hidden="true" />
            {t("wa_support_new_ticket")}
          </Button>
        {/snippet}
      </ScreenHeading>
    {/if}

    {#if createOpen}
      <div class="support-create-panel">
        <div class="support-create-panel-inner">
          <div class="support-create-details">
            <label class="support-field">
              <span>{t("wa_support_subject")}</span>
              <Input
                class="input"
                bind:value={subject}
                maxlength={maxSubjectLength}
                placeholder={t("wa_support_subject_placeholder")}
              />
            </label>
            <SupportTicketFields
              {categories}
              bind:category={() => selectedCategory, (value) => (category = value)}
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
                onSend={createTicket}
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
    {/if}
  </Card>

  {#if !createOpen}
    <Card class="support-list-card">
      <Tabs.Root
        value={statusFilter}
        onValueChange={(value) => supportStore.setStatusFilter(value || "all")}
        class="support-status-tabs"
      >
        <Tabs.List class="support-status-tabs-list" aria-label={t("wa_support_filter_label")}>
          {#each statusTabs as tab (tab.value)}
            <Tabs.Trigger value={tab.value} class="support-status-tabs-trigger">
              <span>{tab.label}</span>
              <b>{tab.count}</b>
            </Tabs.Trigger>
          {/each}
        </Tabs.List>
      </Tabs.Root>

      {#if listReveal.phase === "skeleton"}
        <ScrollArea class="support-ticket-list-scroll" maxHeight="none">
          <div
            class="support-user-list-skeleton motion-fade-up"
            role="status"
            aria-label={t("wa_loading")}
          >
            {#each Array(listReveal.skeletonCount) as _, index (index)}
              <article class="support-user-ticket-skeleton">
                <span class="support-user-ticket-skeleton-main">
                  <Skeleton variant="title" width="min(420px, 76%)" />
                  <Skeleton variant="short" width="min(260px, 58%)" />
                </span>
                <span class="support-user-ticket-skeleton-side">
                  <Skeleton variant="badge" width="92px" />
                  <Skeleton variant="tiny" width="64px" />
                </span>
              </article>
            {/each}
          </div>
        </ScrollArea>
      {:else if listReveal.phase === "pending"}
        <div class="support-list-probe" aria-hidden="true"></div>
      {:else if visibleTickets.length}
        <ScrollArea class="support-ticket-list-scroll" maxHeight="none">
          <div class="ticket-list">
            {#each visibleTickets as ticket (ticket.ticket_id)}
              <TicketCard
                {ticket}
                {locale}
                {t}
                onOpen={(item: TicketRecord) => supportStore.openTicket(item.ticket_id || 0)}
              />
            {/each}
          </div>
        </ScrollArea>
      {:else}
        <div class="support-empty-state" in:fade={{ duration: 180 }}>
          <MessageSquarePlus size={34} />
          <strong>{emptyState.title}</strong>
          <small>{emptyState.hint}</small>
        </div>
      {/if}
    </Card>
  {/if}
</main>

<style>
  .support-create-header {
    display: grid;
    grid-template-columns: 44px minmax(0, 1fr);
    align-items: center;
    gap: 12px;
  }

  .support-create-header h1 {
    margin: 0;
    outline: none;
    font-size: 20px;
    line-height: 1.3;
  }

  :global(.phone-screen > main.content.support-screen--create) {
    height: calc(100dvh - 68px);
    min-height: 0;
    grid-template-rows: minmax(0, 1fr);
    align-content: stretch;
    overflow: hidden;
    padding-bottom: 0;
  }

  :global(.support-screen--create > .support-create-card) {
    min-height: 0;
    grid-template-rows: auto minmax(0, 1fr);
    gap: 18px;
    overflow: hidden;
    padding: 18px;
  }

  :global(.support-create-card .support-create-panel) {
    min-height: 0;
    grid-template-rows: minmax(0, 1fr);
    border: 0;
    background: transparent;
    box-shadow: none;
  }

  :global(.support-create-card .support-create-panel-inner) {
    min-height: 0;
    grid-template-rows: auto minmax(0, 1fr);
    gap: 18px;
    padding: 0;
  }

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

  @media (min-width: 1024px) {
    :global(.phone-screen > main.content.support-screen--create) {
      width: 100%;
      max-width: 52rem;
      height: min(40rem, calc(100dvh - 68px));
    }
  }

  @media (max-width: 1023px) {
    :global(body:has(.support-screen--create)) {
      overflow: hidden;
    }

    :global(.phone-screen:has(.support-screen--create)) {
      min-height: 0;
      padding: 0;
    }

    :global(.phone-screen:has(.support-screen--create) > .app-header),
    :global(.phone-screen:has(.support-screen--create) > .bottom-nav) {
      display: none;
    }

    :global(.phone-screen > main.content.support-screen--create) {
      position: fixed;
      inset-inline: 0;
      top: var(--support-create-viewport-top, 0px);
      width: min(100%, 560px);
      height: min(
        var(--support-create-viewport-height, 100dvh),
        calc(var(--tg-viewport-stable-height, 100dvh) - var(--support-create-viewport-top, 0px))
      );
      margin: 0 auto;
      padding: var(--content-safe-area-top) 0 var(--content-safe-area-bottom);
      animation: none;
    }

    :global(.support-screen--create > .support-create-card) {
      border: 0;
      border-radius: 0;
      box-shadow: none;
    }
    :global(.support-screen--compact > .support-create-card) {
      gap: 10px;
      padding: 10px 12px;
    }

    :global(.support-screen--compact .support-create-panel-inner) {
      gap: 10px;
    }
  }
</style>
