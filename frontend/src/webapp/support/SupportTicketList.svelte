<script lang="ts">
  import { fade } from "svelte/transition";
  import Card from "$components/ui/card.svelte";
  import { MessageSquarePlus } from "$components/ui/icons.js";
  import { ScrollArea, Skeleton } from "$components/ui/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import { TicketCard } from "$components/patterns/webapp/index.js";
  import { getSupportStore } from "$lib/webapp/context.js";
  import type { SupportListRevealState } from "$lib/webapp/supportListReveal.js";
  import type { Translate } from "$lib/webapp/types.js";

  type TicketRecord = Record<string, unknown> & { ticket_id?: number };

  let {
    reveal,
    resolved,
    locale,
    t,
  }: {
    /** Decided by the screen, which starts counting before this card is on it. */
    reveal: SupportListRevealState;
    /** The held tickets belong to the open tab. */
    resolved: boolean;
    locale: string;
    t: Translate;
  } = $props();

  const supportStore = getSupportStore();
  const statusFilter = $derived(supportStore.statusFilter);
  const counts = $derived(supportStore.counts);
  const activeFilter = $derived(statusFilter || "all");
  // The store keeps the previous tab's tickets until the new request lands; they are not an answer
  // for the tab the user is looking at now.
  const visibleTickets = $derived(resolved ? supportStore.tickets : []);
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
</script>

<Card data-part="support.list" class="support-list-card">
  <Tabs.Root
    value={statusFilter}
    onValueChange={(value) => supportStore.setStatusFilter(value || "all")}
    class="support-status-tabs"
  >
    <Tabs.List
      data-part="segmented"
      class="support-status-tabs-list"
      aria-label={t("wa_support_filter_label")}
    >
      {#each statusTabs as tab (tab.value)}
        <Tabs.Trigger value={tab.value} class="support-status-tabs-trigger">
          <span>{tab.label}</span>
          <b>{tab.count}</b>
        </Tabs.Trigger>
      {/each}
    </Tabs.List>
  </Tabs.Root>

  {#if reveal.phase === "skeleton"}
    <ScrollArea class="support-ticket-list-scroll" maxHeight="none">
      <div
        class="support-user-list-skeleton motion-fade-up"
        role="status"
        aria-label={t("wa_loading")}
      >
        {#each Array(reveal.skeletonCount) as _, index (index)}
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
  {:else if reveal.phase === "pending"}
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
