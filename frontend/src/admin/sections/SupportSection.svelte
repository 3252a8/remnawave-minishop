<script lang="ts">
  import { getAdminSupportStore, getBroadcastStore } from "$lib/admin/context";
  import { registerSectionCreate } from "$lib/admin/sectionActions.svelte";
  import { buttonsForPayload } from "$lib/admin/stores/broadcastStore.svelte";
  import type { BroadcastButtonDraft } from "$lib/admin/stores/broadcastStore.svelte";
  import {
    supportReplyButtonsFromDescriptors,
    supportReplyTextForInsertion,
  } from "$lib/admin/supportReplyDraft";
  import { supportMessageImageUrls } from "$lib/messageImage";
  import { escapeHtml } from "$lib/richtext/escape";
  import { supportCategoryOptions } from "$lib/webapp/supportCategories";
  import { onMount, tick } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { followTicketMessages } from "$lib/followTicketMessages";
  import { observeVisualViewport } from "$lib/visualViewport";
  import {
    AdminButton,
    AdminEmptyState,
    AdminListToolbar,
    AdminField,
    AdminSelect,
    SupportInboxRow,
    SupportTicketHeader,
    SupportUserContextPanel,
  } from "$components/patterns/admin/index.js";
  import SupportComposer from "$components/patterns/admin/SupportComposer.svelte";
  import SupportCreateDialog from "./SupportCreateDialog.svelte";
  import { TicketMessageBubble, TypingIndicator } from "$components/patterns/webapp/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import AdminExtensionPoint from "./AdminExtensionPoint.svelte";
  import { dynamicComponent } from "../adminLazyComponents";
  import type { AdminSupportReplyButton, AdminSupportTicketContext } from "./extensionTypes";
  import { Input, ScrollArea, Skeleton } from "$components/ui/index.js";
  import { ExternalLink, FileText, Info, MessageSquare, Sliders } from "$components/ui/icons.js";
  import { documentHref } from "$lib/webapp/informationPages.js";
  import { withRoutePrefix } from "$lib/webapp/routes.js";
  import type {
    AdminSupportTicketsCreateResult,
    SupportFilters,
    SupportMessage,
    SupportTicket,
    SupportUser,
  } from "../../lib/admin/stores/supportStore";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type ComponentCallback = () => void;
  type TicketPatch = Record<string, unknown>;

  let {
    at = (key) => key,
    t = (key, _params, fallback) => fallback || key,
    initialTicketId = null,
    currentLang = "en",
    panelStatusBadge,
    brand = {},
    resolvedAvatarUrl = () => "",
    onOpenUserCard = () => {},
    routePrefix = "",
  }: {
    at?: TranslateFn;
    t?: TranslateFn;
    initialTicketId?: number | string | null;
    currentLang?: string;
    panelStatusBadge?: (user: { panel_status: string }) => { label: string };
    brand?: Record<string, unknown>;
    resolvedAvatarUrl?: (user: SupportUser | Record<string, unknown>) => string;
    onOpenUserCard?: (userId: number | string | undefined) => void;
    routePrefix?: string;
  } = $props();

  const supportStore = getAdminSupportStore();
  // Shortcodes and promo codes are advertised once for every authored message,
  // so the reply composer offers exactly what the broadcast screen offers.
  const broadcastStore = getBroadcastStore();
  function emptyDraft() {
    return { body: "", images: [] as File[], buttons: [] as BroadcastButtonDraft[] };
  }

  let drafts = $state({ reply: emptyDraft(), note: emptyDraft() });
  let draftTicketId: number | null = null;
  let messagesScrollEl = $state<HTMLElement | null>(null);
  const compact = new MediaQuery("max-width: 720px", false);
  let mobilePanel = $state<"details" | "extensions" | null>(null);
  let extensionTitle = $state("");
  let mobilePanelTrigger: HTMLButtonElement | undefined;
  let composer = $state<ReturnType<typeof SupportComposer>>();
  let viewportHeight = $state("100dvh");
  let viewportTop = $state("0px");
  let filtersOpen = $state(false);
  let createOpen = $state(false);
  const tickets: SupportTicket[] = $derived(supportStore.tickets || []);
  const stats = $derived(
    supportStore.stats || {
      active: 0,
      closed: 0,
      open: 0,
      awaiting_admin: 0,
      awaiting_user: 0,
      total_unread_admin: 0,
      unread_by_status: {},
    }
  );
  const loading = $derived(Boolean(supportStore.loading));
  const ticketFilters: SupportFilters = $derived(
    supportStore.filters || {
      status: "active",
      priority: "",
      category: "",
      search: "",
      sort: "importance_desc",
    }
  );
  const openedTicketId: number | null = $derived(supportStore.openedTicketId || null);
  const openedTicket: SupportTicket | null = $derived(supportStore.openedTicket || null);
  const messages: SupportMessage[] = $derived(supportStore.messages || []);
  const peerTyping = $derived(supportStore.peerTyping);
  const userSnapshot: SupportUser | null = $derived(supportStore.userSnapshot || null);
  const sending = $derived(Boolean(supportStore.sending));
  const composerInternalNote = $derived(Boolean(supportStore.composerInternalNote));
  const activeDraft = $derived(composerInternalNote ? drafts.note : drafts.reply);
  const priorityFilterChange = ((value: string) =>
    setFilterAndLoad("priority", value)) as ComponentCallback;
  const categoryFilterChange = ((value: string) =>
    setFilterAndLoad("category", value)) as ComponentCallback;
  const sortFilterChange = ((value: string) =>
    setFilterAndLoad("sort", value)) as ComponentCallback;
  const openTicketFromRow = ((item: SupportTicket) =>
    void supportStore.openTicket(item.ticket_id || 0)) as ComponentCallback;
  const patchTicketFromHeader = ((updates: TicketPatch) =>
    void supportStore.patchTicket(updates)) as ComponentCallback;
  const openSupportUser = ((userId: number | string | undefined) =>
    onOpenUserCard(userId)) as ComponentCallback;
  const sendComposerReply = (body: string, images: File[]) => void send(body, images);
  const maxBodyLength = 4000;
  const imageViewerLabels = $derived({
    open: at("image_viewer_open", {}, "Open image"),
    title: at("image_viewer_title", {}, "Image"),
    close: at("image_viewer_close", {}, "Close image"),
    zoomIn: at("image_viewer_zoom_in", {}, "Zoom in"),
    zoomOut: at("image_viewer_zoom_out", {}, "Zoom out"),
    reset: at("image_viewer_reset", {}, "Reset zoom"),
  });

  function unreadIn(...statuses: string[]): number {
    return statuses.reduce((sum, status) => sum + (stats.unread_by_status?.[status] || 0), 0);
  }

  // A dot marks a tab with something the team has not opened yet.
  const statusTabs = $derived([
    {
      value: "active",
      label: at("support_filter_active", {}, "Open"),
      count: stats?.active || 0,
      fresh: stats?.open || 0,
      unread: unreadIn("open", "awaiting_admin", "awaiting_user"),
    },
    {
      value: "awaiting_admin",
      label: at("support_status_awaiting_admin", {}, "Awaiting admin"),
      count: stats?.awaiting_admin || 0,
      fresh: 0,
      unread: unreadIn("awaiting_admin"),
    },
    {
      value: "awaiting_user",
      label: at("support_status_awaiting_user", {}, "Awaiting user"),
      count: stats?.awaiting_user || 0,
      fresh: 0,
      unread: unreadIn("awaiting_user"),
    },
    {
      value: "closed",
      label: at("support_filter_closed", {}, "Closed"),
      count: stats?.closed || 0,
      fresh: 0,
      unread: unreadIn("resolved", "closed"),
    },
  ]);

  function attentionLabel(tab: { fresh: number; unread: number }): string {
    return [
      tab.fresh ? `${at("support_summary_new", {}, "New")}: ${tab.fresh}` : "",
      tab.unread ? `${at("support_unread", {}, "Unread")}: ${tab.unread}` : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  const priorityFilterOptions = $derived([
    { value: "all", label: at("support_filter_all_priorities", {}, "Any priority") },
    { value: "low", label: at("support_priority_low", {}, "Low") },
    { value: "normal", label: at("support_priority_normal", {}, "Normal") },
    { value: "high", label: at("support_priority_high", {}, "High") },
    { value: "urgent", label: at("support_priority_urgent", {}, "Urgent") },
  ]);
  const categoryOptions = $derived(supportCategoryOptions(supportStore.pluginCategories, t));
  const categoryFilterOptions = $derived([
    { value: "all", label: at("support_filter_all_categories", {}, "All categories") },
    ...categoryOptions,
  ]);
  const categoryLabels = $derived(
    new Map(categoryOptions.map(({ value, label }) => [value, label]))
  );
  const sortOptions = $derived([
    { value: "importance_desc", label: at("support_sort_importance_desc", {}, "Most important") },
    { value: "updated_desc", label: at("sort_updated_desc", {}, "Newest activity") },
    { value: "updated_asc", label: at("sort_updated_asc", {}, "Oldest activity") },
    { value: "created_desc", label: at("sort_created_desc", {}, "Newest created") },
    { value: "created_asc", label: at("sort_created_asc", {}, "Oldest created") },
  ]);
  const ticketReady = $derived(Boolean(openedTicket && openedTicket.ticket_id === openedTicketId));
  // The request finished without a ticket (deleted, wrong id): say so instead of
  // leaving the skeleton up behind a toast.
  const ticketMissing = $derived(
    Boolean(openedTicketId) && !ticketReady && !supportStore.detailLoading
  );
  const ticketExtensionContext = $derived.by(() => {
    const ticket = openedTicket;
    const ticketId = Number(openedTicketId);
    const revision = ticket?.revision ?? 1;
    return {
      ticketId,
      ticket,
      revision,
      replyButtonsSupported: true,
      insertReplyDraft: (text: string, buttons?: readonly AdminSupportReplyButton[]) => {
        if (
          typeof text !== "string" ||
          !openedTicket ||
          Number(openedTicket.ticket_id) !== ticketId ||
          Number(openedTicketId) !== ticketId ||
          (openedTicket.revision ?? 1) !== revision
        )
          return false;
        const nextText = supportReplyTextForInsertion(text, maxBodyLength, buttons === undefined);
        if (nextText === null) return false;
        const nextButtons =
          buttons === undefined ? undefined : supportReplyButtonsFromDescriptors(buttons);
        if (nextButtons === null) return false;
        if (composerInternalNote) supportStore.toggleInternalNote();
        drafts.reply.body = escapeHtml(nextText);
        if (nextButtons !== undefined) drafts.reply.buttons = nextButtons;
        mobilePanel = null;
        void tick().then(() => {
          if (openedTicketId === ticketId && !composerInternalNote) composer?.focusEditor();
        });
        return true;
      },
      refreshTicket: async () => {
        if (Number(openedTicketId) === ticketId)
          await supportStore.openTicket(ticketId, { skipPush: true });
      },
    } satisfies AdminSupportTicketContext & { ticket: SupportTicket | null };
  });
  const modalTitle = $derived(
    ticketReady
      ? openedTicket?.subject || ""
      : openedTicketId
        ? at("support_ticket_number", { id: openedTicketId }, "Ticket #{id}")
        : at("support_ticket_dialog", {}, "Support conversation")
  );
  const modalDescription = $derived(
    ticketReady
      ? at("support_ticket_number", { id: openedTicketId }, "Ticket #{id}")
      : ticketMissing
        ? ""
        : at("loading", {}, "Loading…")
  );
  const openedTicketUser = $derived(openedTicket?.user || {});
  const openedTicketUserAvatarUrl = $derived(resolvedAvatarUrl(openedTicketUser));
  const openedTicketUserInitials = $derived(userInitials(openedTicketUser));
  $effect(() => {
    if (draftTicketId !== openedTicketId) {
      draftTicketId = openedTicketId;
      drafts = { reply: emptyDraft(), note: emptyDraft() };
      mobilePanel = null;
    }
  });

  onMount(() => {
    supportStore.loadList();
    // The panel already polls the counters for the sidebar badge; this only
    // refreshes them for the summary the moment the screen opens.
    supportStore.loadStats();
    if (initialTicketId) supportStore.openTicket(initialTicketId, { skipPush: true });
    return observeVisualViewport(({ height, top }) => {
      viewportHeight = height + "px";
      viewportTop = top + "px";
    });
  });

  async function send(body: string, images: File[]): Promise<void> {
    const draft = activeDraft;
    const ticketId = openedTicketId;
    const viewport = messagesScrollEl;
    const buttons = draft.buttons;
    const sent = await supportStore.sendReply(body, {
      bodyFormat: "html",
      buttons: composerInternalNote ? [] : buttonsForPayload(buttons),
      image: images,
    });
    // A late response belongs to the submitted draft even if the operator
    // changes tickets, switches audience or edits the reply in the meantime.
    if (!sent) return;
    if (draft.body === body && draft.images === images && draft.buttons === buttons) {
      Object.assign(draft, emptyDraft());
    }
    await tick();
    if (viewport && messagesScrollEl === viewport && openedTicketId === ticketId) {
      viewport.scrollTop = viewport.scrollHeight;
    }
  }

  function closeMobilePanel(): void {
    mobilePanel = null;
    const trigger = mobilePanelTrigger;
    void tick().then(() => trigger?.focus({ preventScroll: true }));
  }

  function closeTicketModal(): void {
    // The launcher can still hold focus when Escape arrives in the opening frame.
    if (compact.current && mobilePanel) closeMobilePanel();
    else supportStore.closeTicketView();
  }

  function setFilter(key: keyof SupportFilters, value: string): void {
    supportStore.setFilter(key, value === "all" ? "" : value);
  }

  function setFilterAndLoad(key: keyof SupportFilters, value: string): void {
    setFilter(key, value);
    void supportStore.loadList();
  }

  const listFiltered = $derived(
    Boolean(
      String(ticketFilters.search || "").trim() || ticketFilters.priority || ticketFilters.category
    )
  );
  const emptyTitle = $derived(
    listFiltered
      ? at("support_empty_filtered", {}, "Nothing matches the filters")
      : ticketFilters.status === "closed"
        ? at("support_empty_closed", {}, "No closed tickets")
        : ticketFilters.status === "awaiting_admin"
          ? at("support_empty_awaiting_admin", {}, "No tickets awaiting a reply")
          : ticketFilters.status === "awaiting_user"
            ? at("support_empty_awaiting_user", {}, "No tickets awaiting the user")
            : at("support_empty_active", {}, "No open tickets")
  );
  const emptyHint = $derived(
    listFiltered
      ? at("support_empty_filtered_hint", {}, "Change the search or reset the filters.")
      : ticketFilters.status === "closed"
        ? at("support_empty_closed_hint", {}, "Tickets move here once they are closed.")
        : at(
            "support_empty_hint",
            {},
            "Requests users send from the bot and the mini app appear here."
          )
  );

  function resetListFilters(): void {
    setFilter("search", "");
    setFilter("priority", "");
    setFilter("category", "");
    void supportStore.loadList();
  }

  function messageT(key: string, params: Record<string, unknown> = {}, fallback = ""): string {
    if (key.startsWith("wa_support_")) {
      return at(key.replace("wa_support_", "support_"), params, fallback || key);
    }
    return at(key, params, fallback || key);
  }

  function userInitials(user: SupportUser | Record<string, unknown>): string {
    const source =
      [user?.first_name, user?.last_name].filter(Boolean).join(" ").trim() ||
      user?.username ||
      user?.email ||
      String(user?.user_id || "");
    const clean = String(source).replace(/^@/, "").trim();
    const parts = clean.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    return (clean.slice(0, 2) || "U").toUpperCase();
  }

  function ticketUserDisplayName(): string {
    const user = openedTicketUser || {};
    const fullName = [user.first_name, user.last_name].filter(Boolean).join(" ").trim();
    return (
      snapshotName(userSnapshot) ||
      fullName ||
      user.username ||
      user.email ||
      String(user.user_id || "")
    );
  }

  function snapshotName(snapshot: SupportUser | null): string {
    return String(snapshot?.name || "").trim();
  }

  function messageAuthorName(message: SupportMessage): string {
    if (message?.author_label) return message.author_label;
    if (message?.author_name) return message.author_name;
    if (message?.author_role === "user") return ticketUserDisplayName();
    if (message?.author_role === "admin") return at("support_role_admin", {}, "Admin");
    if (message?.author_role === "connector")
      return at("support_role_connector", {}, "Automated support");
    return "";
  }

  function handleSearchInput(event: Event): void {
    const input = event.currentTarget as HTMLInputElement | null;
    supportStore.setFilter("search", input?.value || "");
  }

  function handleSearchKeydown(event: KeyboardEvent): void {
    if (event.key === "Enter") void supportStore.loadList();
  }

  $effect(() =>
    registerSectionCreate("support", at("support_create_button", {}, "New ticket"), () => {
      createOpen = true;
    })
  );

  function handleTicketsCreated(result: AdminSupportTicketsCreateResult): void {
    createOpen = false;
    if (result.created_count === 1 && result.ticket?.ticket_id) {
      void supportStore.openTicket(result.ticket.ticket_id);
      return;
    }
    if (ticketFilters.status === "closed" || ticketFilters.status === "awaiting_admin") {
      supportStore.setStatusView("active");
    }
  }

  $effect(() => {
    const viewport = messagesScrollEl;
    if (!viewport || !openedTicketId || !ticketReady) return;
    return followTicketMessages(viewport);
  });
</script>

{#snippet supportFilterControls()}
  <AdminField label={at("support_priority", {}, "Priority")}>
    <AdminSelect
      value={ticketFilters.priority || "all"}
      items={priorityFilterOptions}
      ariaLabel={at("support_priority", {}, "Priority")}
      onValueChange={priorityFilterChange}
    />
  </AdminField>
  <AdminField label={at("support_category", {}, "Category")}>
    <AdminSelect
      value={ticketFilters.category || "all"}
      items={categoryFilterOptions}
      ariaLabel={at("support_category", {}, "Category")}
      onValueChange={categoryFilterChange}
    />
  </AdminField>
  <AdminField label={at("sort", {}, "Sort")}>
    <AdminSelect
      value={ticketFilters.sort || "importance_desc"}
      items={sortOptions}
      ariaLabel={at("sort", {}, "Sort")}
      onValueChange={sortFilterChange}
    />
  </AdminField>
{/snippet}

<div class="support-admin-layout">
  <section class="support-admin-list-panel">
    <div
      class="support-admin-ticket-tabs"
      role="group"
      aria-label={at("support_status", {}, "Status")}
    >
      {#each statusTabs as tab (tab.value)}
        {const attention = $derived(attentionLabel(tab))}
        <button
          type="button"
          title={attention || undefined}
          class={{ active: ticketFilters.status === tab.value }}
          aria-pressed={ticketFilters.status === tab.value}
          onclick={() => supportStore.setStatusView(tab.value)}
        >
          <span>{tab.label}</span>
          <b>{tab.count}</b>
          {#if attention}
            <span class="support-tab-dot" aria-hidden="true"></span>
            <span class="sr-only">{attention}</span>
          {/if}
        </button>
      {/each}
    </div>

    <AdminListToolbar
      class="support-list-toolbar"
      mobileFilterMode="dialog"
      onsubmit={() => supportStore.loadList()}
    >
      {#snippet search()}
        <Input
          class="input"
          type="search"
          aria-label={at("support_search", {}, "Search")}
          placeholder={at("support_search", {}, "Search")}
          value={ticketFilters.search}
          oninput={handleSearchInput}
          onkeydown={handleSearchKeydown}
        />
      {/snippet}
      {#snippet searchActions()}
        <AdminButton type="submit">{at("find", {}, "Find")}</AdminButton>
      {/snippet}
      {#snippet mobileFilters()}
        <AdminButton
          aria-label={at("filters", {}, "Filters")}
          aria-haspopup="dialog"
          aria-expanded={filtersOpen}
          onclick={() => (filtersOpen = true)}
        >
          <Sliders size={15} />
        </AdminButton>
      {/snippet}
      {#snippet filters()}
        {@render supportFilterControls()}
      {/snippet}
    </AdminListToolbar>

    {#if loading}
      <div class="support-ticket-list-skeleton" aria-label={at("loading", {}, "Loading…")}>
        {#each Array(6) as _, index (index)}
          <article class="support-ticket-row-skeleton">
            <Skeleton variant="dot" width="38px" height="38px" />
            <span class="support-ticket-row-skeleton-main">
              <Skeleton variant="title" width="min(380px, 74%)" />
              <Skeleton variant="short" width="min(280px, 58%)" />
            </span>
            <span class="support-ticket-row-skeleton-side">
              <Skeleton variant="badge" width="92px" />
              <Skeleton variant="tiny" width="64px" />
            </span>
          </article>
        {/each}
      </div>
    {:else if !tickets.length}
      <AdminEmptyState title={emptyTitle} description={emptyHint}>
        {#snippet icon()}<MessageSquare size={20} />{/snippet}
        {#snippet actions()}
          {#if listFiltered}
            <AdminButton onclick={resetListFilters}>
              {at("reset_filters", {}, "Reset filters")}
            </AdminButton>
          {:else if ticketFilters.status !== "closed"}
            <AdminButton variant="primary" onclick={() => (createOpen = true)}>
              {at("support_create_button", {}, "New ticket")}
            </AdminButton>
          {/if}
        {/snippet}
      </AdminEmptyState>
    {:else}
      <ScrollArea class="support-inbox-list" maxHeight="none">
        <div class="support-inbox-list-inner">
          {#each tickets as ticket (ticket.ticket_id)}
            <SupportInboxRow
              {ticket}
              categoryLabel={categoryLabels.get(ticket.category)}
              active={openedTicketId === ticket.ticket_id}
              {currentLang}
              {at}
              onOpen={openTicketFromRow}
            />
          {/each}
        </div>
      </ScrollArea>
    {/if}
  </section>
</div>

<Dialog
  open={filtersOpen}
  title={at("filters", {}, "Filters")}
  closeLabel={at("close", {}, "Close")}
  onclose={() => (filtersOpen = false)}
  class="admin-dialog support-filter-dialog"
>
  <div class="support-filter-sheet">
    {@render supportFilterControls()}
    <AdminButton variant="primary" onclick={() => (filtersOpen = false)}>
      {at("done", {}, "Done")}
    </AdminButton>
  </div>
</Dialog>

<SupportCreateDialog
  open={createOpen}
  {at}
  {categoryOptions}
  {maxBodyLength}
  onclose={() => (createOpen = false)}
  oncreated={handleTicketsCreated}
/>

{#snippet ticketInfo()}
  <SupportTicketHeader
    ticket={openedTicket}
    {categoryOptions}
    {at}
    onPatch={patchTicketFromHeader}
    onClose={() => supportStore.closeTicket()}
  />
  <SupportUserContextPanel
    ticket={openedTicket}
    snapshot={userSnapshot || {}}
    statusLabel={panelStatusBadge?.({ panel_status: userSnapshot?.panel_status || "" }).label}
    {at}
    onOpenUser={openSupportUser}
  />
{/snippet}

{#snippet helpArticleLink()}
  {#if openedTicket?.help_article}
    {const article = $derived(openedTicket.help_article)}
    <a
      class="support-help-article"
      href={withRoutePrefix(documentHref(article.slug), routePrefix)}
      target="_blank"
      rel="noreferrer noopener"
    >
      <FileText size={17} aria-hidden="true" />
      <span><small>{at("support_help_article")}</small> {article.title}</span>
      <ExternalLink size={15} aria-hidden="true" />
    </a>
  {/if}
{/snippet}

{#snippet ticketExtensions()}
  <div class="support-ticket-extensions">
    <AdminExtensionPoint target="admin.support.ticket.content" context={ticketExtensionContext} />
  </div>
{/snippet}

{#snippet mobileTicketHeading()}
  <div class="support-mobile-title">
    <div>
      <h2>{modalTitle}</h2>
      <p>{modalDescription}</p>
    </div>
    <AdminExtensionPoint target="admin.support.ticket.content" context={ticketExtensionContext}>
      {#snippet launcher(label, launch)}
        {const title = $derived(label || at("support_ticket_tools", {}, "Ticket tools"))}
        {const LaunchIcon = $derived(launch.icon ? dynamicComponent(launch.icon) : null)}
        {const name = $derived(
          launch.badge
            ? at("support_ticket_tools_attention", { label: title }, `${title}: needs attention`)
            : title
        )}
        <AdminButton
          class={LaunchIcon ? "support-extension-trigger is-icon" : "support-extension-trigger"}
          size={LaunchIcon ? "icon" : undefined}
          variant={LaunchIcon ? "ghost" : undefined}
          title={name}
          aria-label={name}
          aria-haspopup="dialog"
          onclick={(event) => {
            extensionTitle = title;
            mobilePanelTrigger = event.currentTarget as HTMLButtonElement;
            mobilePanel = "extensions";
          }}
          >{#if LaunchIcon}<LaunchIcon size={17} />{:else}<span>{title}</span
            >{/if}{#if launch.badge}<span
              class="support-extension-badge"
              data-tone={launch.badge}
              aria-hidden="true"
            ></span>{/if}</AdminButton
        >
      {/snippet}
    </AdminExtensionPoint>
    <AdminButton
      size="icon"
      variant="ghost"
      aria-label={at("support_ticket_details", {}, "Ticket details")}
      title={at("support_ticket_details", {}, "Ticket details")}
      aria-haspopup="dialog"
      onclick={(event) => {
        mobilePanelTrigger = event.currentTarget as HTMLButtonElement;
        mobilePanel = "details";
      }}
    >
      <Info size={17} />
    </AdminButton>
  </div>
{/snippet}

<div style:--support-viewport-height={viewportHeight} style:--support-viewport-top={viewportTop}>
  <Dialog
    open={Boolean(openedTicketId)}
    title={modalTitle}
    description={modalDescription}
    closeLabel={at("close", {}, "Close")}
    onclose={closeTicketModal}
    headerContent={compact.current && ticketReady ? mobileTicketHeading : undefined}
    class={ticketReady
      ? "admin-dialog support-ticket-dialog support-ticket-dialog-chat"
      : "admin-dialog support-ticket-dialog"}
  >
    {#if ticketMissing}
      <!-- The whole dialog becomes the state: icon, title, what happened and
         where to go, instead of a small card at the top of an empty modal. -->
      <div class="support-ticket-missing" role="status">
        <span class="support-ticket-missing-icon" aria-hidden="true"
          ><MessageSquare size={26} /></span
        >
        <h3>{at("support_ticket_missing", {}, "Ticket not found")}</h3>
        <p>
          {at(
            "support_ticket_missing_hint",
            {},
            "It may have been deleted or merged. Pick a conversation from the list."
          )}
        </p>
        <div class="support-ticket-missing-actions">
          <AdminButton
            onclick={() => {
              closeTicketModal();
              void supportStore.loadList();
            }}>{at("support_ticket_missing_back", {}, "Back to conversations")}</AdminButton
          >
        </div>
      </div>
    {:else if !ticketReady}
      <div class="support-ticket-dialog-skeleton">
        <Skeleton variant="title" width="70%" />
        <Skeleton variant="short" width="44%" />
        <Skeleton variant="block" height="94px" />
        <Skeleton variant="block" height="220px" />
        <Skeleton variant="block" height="132px" />
      </div>
    {:else}
      <div class="support-ticket-dialog-body">
        {#if !compact.current}{@render ticketInfo()}{/if}
        <ScrollArea
          bind:element={messagesScrollEl}
          maxHeight="none"
          class="support-admin-message-scroll scroll-area--mono"
        >
          <div class="support-admin-messages">
            {@render helpArticleLink()}
            {#if messages.length}
              {#each messages as message, index (`${openedTicketId}:${message.message_id ?? index}`)}
                <TicketMessageBubble
                  role={message.author_role}
                  body={message.body}
                  bodyFormat={message.body_format}
                  imageUrls={supportMessageImageUrls(message, true)}
                  loadImage={supportStore.loadImage}
                  loadCustomEmojiMedia={supportStore.loadCustomEmojiMedia}
                  buttons={message.buttons}
                  createdAt={message.created_at ?? undefined}
                  isInternalNote={message.is_internal_note}
                  perspective="admin"
                  locale={currentLang}
                  supportBrand={brand}
                  {imageViewerLabels}
                  userAvatarUrl={openedTicketUserAvatarUrl}
                  userInitials={openedTicketUserInitials}
                  authorName={messageAuthorName(message)}
                  onopenuser={openedTicketUser.user_id
                    ? () => onOpenUserCard(openedTicketUser.user_id ?? undefined)
                    : undefined}
                  openUserLabel={at("payments_open_user", {}, "Open user card")}
                  readByUserAt={message.read_by_user_at}
                  readByAdminAt={message.read_by_admin_at}
                  t={messageT}
                />
              {/each}
            {:else}
              <div class="admin-empty-state">
                {at("support_no_messages", {}, "No messages yet")}
              </div>
            {/if}
          </div>
        </ScrollArea>
        {#if peerTyping}
          <TypingIndicator label={at("support_user_typing", {}, "User is typing…")} />
        {/if}
        {#if !compact.current}
          {@render ticketExtensions()}
        {/if}
        {#each [activeDraft] as draft (draft)}
          <SupportComposer
            bind:this={composer}
            bind:value={draft.body}
            bind:images={draft.images}
            bind:buttons={draft.buttons}
            internal={composerInternalNote}
            {sending}
            maxLength={maxBodyLength}
            {at}
            shortcodes={broadcastStore.broadcastShortcodes}
            promoOptions={broadcastStore.broadcastPromoOptions}
            promoOptionsLoading={broadcastStore.broadcastPromoOptionsLoading}
            promoOptionsLoaded={broadcastStore.broadcastPromoOptionsLoaded}
            onRequestShortcodes={broadcastStore.loadShortcodes}
            onRequestPromoOptions={broadcastStore.loadPromoOptions}
            onToggleInternal={() => {
              supportStore.toggleInternalNote();
              void tick().then(() =>
                document.getElementById("support-internal-note")?.focus({ preventScroll: true })
              );
            }}
            onSend={sendComposerReply}
            onTyping={supportStore.notifyTyping}
          />
        {/each}
      </div>
    {/if}
  </Dialog>

  <Dialog
    open={compact.current && mobilePanel === "details" && ticketReady}
    description={modalTitle}
    title={at("support_ticket_details", {}, "Ticket details")}
    closeLabel={at("close", {}, "Close")}
    onclose={closeMobilePanel}
    class="admin-dialog support-ticket-info"
  >
    {@render ticketInfo()}
  </Dialog>
  <Dialog
    open={compact.current && mobilePanel === "extensions" && ticketReady}
    title={extensionTitle}
    description={modalTitle}
    closeLabel={at("close", {}, "Close")}
    onclose={closeMobilePanel}
    class="admin-dialog support-ticket-tools"
  >
    {@render ticketExtensions()}
  </Dialog>
</div>

<style>
  .support-help-article {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 44px;
    padding: 8px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
    background: var(--admin-surface-2);
    color: var(--admin-text);
    font-size: 13px;
    line-height: 1.35;
    text-decoration: none;
  }
  .support-help-article:hover {
    border-color: var(--admin-border-strong);
  }
  .support-help-article:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
  .support-help-article > span {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .support-help-article small {
    color: var(--admin-muted);
    font-size: inherit;
  }
  .support-help-article > :global(svg) {
    flex: none;
    color: var(--admin-muted);
  }
  .support-help-article > :global(svg:first-child) {
    color: var(--accent-readable, var(--accent));
  }
</style>
