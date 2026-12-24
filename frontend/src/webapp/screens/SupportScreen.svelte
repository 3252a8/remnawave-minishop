<script lang="ts">
  import { onDestroy, onMount, tick, untrack } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import type TicketComposerComponent from "$components/patterns/webapp/TicketComposer.svelte";
  import { ArrowLeft, LifeBuoy, MessageSquarePlus } from "$components/ui/icons.js";
  import Card from "$components/ui/card.svelte";
  import { Button } from "$components/ui/index.js";
  import { observeVisualViewport } from "$lib/visualViewport";
  import { getSupportHelpStore, getSupportStore } from "$lib/webapp/context";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";
  import type { PostPayload } from "$lib/webapp/publicApi";
  import { supportCategoryOptions } from "$lib/webapp/supportCategories.js";
  import {
    clearSupportDraft,
    readSupportDraft,
    supportDraftScope,
    writeSupportDraft,
  } from "$lib/webapp/supportDrafts.js";
  import {
    suggestHelp,
    type HelpActions,
    type HelpArticle,
    type HelpTopic,
  } from "$lib/webapp/supportHelp.js";
  import type { SupportTicketCounts } from "$lib/webapp/supportListHint.js";
  import {
    expectedTicketCount,
    readSupportCountsHint,
    writeSupportCountsHint,
  } from "$lib/webapp/supportListHint.js";
  import type { SupportListRevealState } from "$lib/webapp/supportListReveal.js";
  import { createSupportListReveal } from "$lib/webapp/supportListReveal.js";
  import { createSupportNavigation } from "$lib/webapp/supportNavigation.svelte.js";
  import SupportCreateForm from "../support/SupportCreateForm.svelte";
  import SupportHelp from "../support/SupportHelp.svelte";
  import SupportHelpDesk from "../support/SupportHelpDesk.svelte";
  import SupportHelpPages from "../support/SupportHelpPages.svelte";
  import SupportTicketList from "../support/SupportTicketList.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type DraftPayload = {
    category: NonNullable<PostPayload<"/api/support/tickets">["category"]>;
    paymentId: string;
    body: string;
    article: string;
    articleSubject: string;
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
    helpAvailable = false,
    helpActions = {},
    visit = 0,
  }: {
    /** The message editor, fetched apart from the ticket list it is not part of. */
    composer: LazyScreen<typeof TicketComposerComponent>;
    t?: Translate;
    locale?: string;
    maxSubjectLength?: number;
    maxBodyLength?: number;
    user?: Record<string, unknown>;
    routePrefix?: string;
    /** The shop has at least one article switched on. */
    helpAvailable?: boolean;
    helpActions?: HelpActions;
    /** Grows with every tap on the section in the menu, also when it is already open. */
    visit?: number;
  } = $props();

  const supportStore = getSupportStore();
  const helpStore = getSupportHelpStore();
  const navigation = createSupportNavigation(() => routePrefix);
  const desktop = new MediaQuery("(min-width: 1024px)");
  let subject = $state("");
  let category = $state<DraftPayload["category"]>("other");
  let paymentId = $state("");
  let body = $state("");
  let images = $state<File[]>([]);
  /** The article a new ticket names, by its address. */
  let articleSlug = $state("");
  /** The subject an article filled in: it goes when the article does, unless it was edited. */
  let articleSubject = $state("");
  let query = $state("");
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

  const view = $derived(navigation.view);
  const createOpen = $derived(view.name === "new");
  const help = $derived(helpStore.help);
  // Without a single article the section is what it was before the help existed.
  const withHelp = $derived(helpAvailable && (!help || help.articles.length > 0));
  const desk = $derived(withHelp && desktop.current);
  const attachedArticle = $derived(
    help?.articles.find((article) => article.slug === articleSlug) ?? null
  );
  const suggestions = $derived(
    help && createOpen && !attachedArticle ? suggestHelp(help, subject) : []
  );

  const categories = $derived(supportCategoryOptions(supportStore.pluginCategories, t));
  const selectedCategory = $derived(
    categories.some((option) => option.value === category) ? category : "other"
  );
  const counts = $derived(supportStore.counts);
  const activeFilter = $derived(supportStore.statusFilter || "all");
  const listResolved = $derived(supportStore.loadedFilter === activeFilter);
  // Live counts beat the cached ones the moment a list response has landed in this session.
  const knownCounts = $derived(supportStore.loadedFilter ? counts : countsHint);
  const expectedCount = $derived(expectedTicketCount(knownCounts, activeFilter));
  // An open ticket is what the customer comes for, so it stands above the help. Until it
  // is known whether there is one, neither card is drawn: they would change places.
  const orderKnown = $derived(Boolean(knownCounts) || listReveal.phase === "content");
  const openedInside = untrack(() => {
    navigation.sync();
    return navigation.view.name !== "home";
  });
  const ticketsFirst = $derived(Boolean(knownCounts?.active) && !(desktop.current && openedInside));
  const draftScope = $derived(supportDraftScope(user));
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
      article: articleSlug,
      articleSubject,
      open: createOpen,
      maxSubjectLength,
    });
  });

  $effect(() => {
    void helpStore.revision;
    if (helpAvailable) void helpStore.load();
  });

  $effect(() => {
    void visit;
    untrack(navigation.sync);
  });

  onMount(() => {
    const stopViewport = observeVisualViewport(({ height, top }) => {
      viewportHeight = `${height}px`;
      viewportTop = `${top}px`;
      compactViewport = height <= 600;
    });
    window.addEventListener("popstate", navigation.sync);
    supportStore.loadList();
    return () => {
      stopViewport();
      window.removeEventListener("popstate", navigation.sync);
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
    navigation.open({ name: "new" });
    await tick();
    createHeading?.focus();
  }

  function detachArticle() {
    if (subject === articleSubject) subject = "";
    articleSlug = "";
    articleSubject = "";
  }

  function writePlain() {
    if (articleSlug) detachArticle();
    void openCreatePage();
  }

  function writeFrom(article: HelpArticle) {
    if (!subject.trim() || subject === articleSubject) {
      subject = article.title.slice(0, maxSubjectLength);
      articleSubject = subject;
    }
    articleSlug = article.slug;
    void openCreatePage();
  }

  const openTopic = (topic: HelpTopic) => navigation.open({ name: "topic", id: topic.id });
  const openArticle = (article: HelpArticle) =>
    navigation.open({ name: "article", slug: article.slug });
  function openHelpHome() {
    query = "";
    navigation.open({ name: "home" });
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
        help_article: attachedArticle?.slug ?? null,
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
      articleSlug = "";
      articleSubject = "";
    }
  }

  function loadCreateDraft(scope: string) {
    const draft = readSupportDraft("new", scope);
    subject = typeof draft?.subject === "string" ? draft.subject.slice(0, maxSubjectLength) : "";
    category = typeof draft?.category === "string" ? draft.category : "other";
    paymentId = typeof draft?.paymentId === "string" ? draft.paymentId : "";
    body = typeof draft?.body === "string" ? draft.body.slice(0, DRAFT_BODY_STORAGE_CAP) : "";
    articleSlug = typeof draft?.article === "string" ? draft.article : "";
    articleSubject = typeof draft?.articleSubject === "string" ? draft.articleSubject : "";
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
      article: draft.article,
      articleSubject: draft.articleSubject,
      open: draft.open || Boolean(draftSubject.trim() || draftBody.trim()),
    });
  }
</script>

{#snippet createForm()}
  <SupportCreateForm
    {composer}
    {t}
    bind:subject
    bind:category={() => selectedCategory, (value) => (category = value)}
    bind:paymentId
    bind:body
    bind:images
    {categories}
    {maxSubjectLength}
    {maxBodyLength}
    {help}
    article={attachedArticle}
    {suggestions}
    onsend={createTicket}
    onopenarticle={openArticle}
    ondetach={detachArticle}
  />
{/snippet}

{#snippet ticketList()}
  <SupportTicketList reveal={listReveal} resolved={listResolved} {locale} {t} />
{/snippet}

{#snippet overview()}
  <Card class="support-overview-card">
    <ScreenHeading title={t("wa_support_title")} stackActions>
      {#snippet icon()}<LifeBuoy />{/snippet}
      {#snippet actions()}
        <Button class="support-new-ticket-button" onclick={writePlain}>
          <MessageSquarePlus size={16} aria-hidden="true" />
          {t("wa_support_new_ticket")}
        </Button>
      {/snippet}
    </ScreenHeading>
  </Card>
{/snippet}

<main
  class={[
    "content with-nav support-screen",
    {
      "support-screen--create": createOpen && !desk,
      "support-screen--compact": createOpen && !desk && compactViewport,
    },
  ]}
  style={`--support-create-viewport-height:${viewportHeight};--support-create-viewport-top:${viewportTop}`}
>
  {#if createOpen && !desk}
    <Card class="support-overview-card support-create-card">
      <header class="support-create-header">
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("wa_back")}
          title={t("wa_back")}
          onclick={() => navigation.back()}
        >
          <ArrowLeft size={20} />
        </Button>
        <h1 bind:this={createHeading} tabindex="-1">{t("wa_support_new_ticket")}</h1>
      </header>
      {@render createForm()}
    </Card>
  {:else if desk}
    {@render overview()}
    {#if orderKnown && ticketsFirst}{@render ticketList()}{/if}
    <SupportHelpDesk
      {help}
      {view}
      bind:query
      language={locale}
      {t}
      actions={helpActions}
      form={createForm}
      ontopic={openTopic}
      onarticle={openArticle}
      onback={navigation.back}
      onwrite={writeFrom}
      onhome={openHelpHome}
    />
    {#if orderKnown && !ticketsFirst}{@render ticketList()}{/if}
  {:else if withHelp && (view.name === "topic" || view.name === "article")}
    <SupportHelpPages
      {help}
      {view}
      {t}
      actions={helpActions}
      onarticle={openArticle}
      onback={navigation.back}
      onwrite={writeFrom}
      onwriteplain={writePlain}
      onhome={openHelpHome}
    />
  {:else}
    {@render overview()}
    {#if !withHelp}
      {@render ticketList()}
    {:else}
      {#if orderKnown && ticketsFirst}{@render ticketList()}{/if}
      <SupportHelp
        help={orderKnown ? help : null}
        bind:query
        language={locale}
        {t}
        ontopic={openTopic}
        onarticle={openArticle}
      />
      {#if orderKnown && !ticketsFirst}{@render ticketList()}{/if}
    {/if}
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

  /* A column, not rows: a theme's title bar is a child of the card too, and it would take
     the row of the heading and push the form down. */
  :global(.support-screen--create > .support-create-card) {
    display: flex;
    flex-direction: column;
    min-height: 0;
    gap: 18px;
    overflow: hidden;
    padding: 18px;
  }

  :global(.support-create-card .support-create-panel) {
    flex: 1 1 0;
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

  @media (min-width: 1024px) {
    /* Above the help the list ends with its last request, not with the window. */
    .support-screen:has(> :global(.support-help-desk)) {
      grid-template-rows: none;
      align-content: start;
    }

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
