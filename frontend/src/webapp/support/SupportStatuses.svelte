<script lang="ts">
  import { TicketCard } from "$components/patterns/webapp/index.js";
  import { getSupportStore } from "$lib/webapp/context";
  import { ticketColumn, TICKET_COLUMNS } from "$lib/webapp/supportColumns";
  import type { Translate } from "$lib/webapp/types.js";

  // «Statuses» (a theme's view of the list of requests, layout.support): every request in
  // the column of its state — waiting for an answer, answered, closed — instead of tabs.
  let { locale, t }: { locale: string; t: Translate } = $props();

  type TicketRecord = (typeof supportStore.tickets)[number];

  const supportStore = getSupportStore();
  // Every state at once: the list asks for all the requests. A new request made beside it
  // brings the open ones alone.
  $effect(() => {
    if (supportStore.statusFilter !== "all") supportStore.setStatusFilter("all");
  });
  const tickets = $derived(supportStore.loadedFilter === "all" ? supportStore.tickets : []);
  const columns = $derived(
    TICKET_COLUMNS.map((column) => ({
      column,
      tickets: tickets.filter((ticket) => ticketColumn(ticket.status) === column),
    }))
  );
</script>

<div class="support-columns" data-part="support.list">
  {#each columns as entry (entry.column)}
    <section class="support-column" data-part-base="card" data-column={entry.column}>
      <h2>
        <span>{t(`wa_support_column_${entry.column}`)}</span>
        <b>{entry.tickets.length}</b>
      </h2>
      {#each entry.tickets as ticket (ticket.ticket_id)}
        <TicketCard
          {ticket}
          {locale}
          {t}
          onOpen={(item: TicketRecord) => supportStore.openTicket(item.ticket_id || 0)}
        />
      {:else}
        <p class="support-column-empty">{t("wa_support_column_empty")}</p>
      {/each}
    </section>
  {/each}
</div>

<style>
  .support-columns {
    display: grid;
    grid-auto-columns: minmax(78%, 1fr);
    grid-auto-flow: column;
    /* A column is as high as its requests: an empty one is a word, not a well. */
    align-items: start;
    gap: 10px;
    margin-inline: calc(-1 * var(--screen-pad, var(--screen-gutter, 18px)));
    padding-inline: var(--screen-pad, var(--screen-gutter, 18px));
    overflow-x: auto;
    scroll-snap-type: x mandatory;
    scroll-padding-inline: var(--screen-pad, var(--screen-gutter, 18px));
    scrollbar-width: none;
  }
  @media (min-width: 1024px) {
    /* Side by side while a column has 210 px; narrower, a column goes under the others
       and takes the width they leave. */
    .support-columns {
      display: flex;
      flex-wrap: wrap;
      margin-inline: 0;
      padding-inline: 0;
      overflow: visible;
    }
    .support-column {
      flex: 1 1 210px;
    }
  }
  .support-column {
    display: grid;
    align-content: start;
    gap: var(--role-space-2, 8px);
    min-width: 0;
    padding: 10px;
    border: 1px solid var(--border);
    border-radius: var(--role-radius-card, var(--radius));
    background: color-mix(in srgb, var(--role-surface-raised, var(--panel)) 70%, transparent);
    scroll-snap-align: start;
  }
  .support-column h2 {
    display: flex;
    justify-content: space-between;
    margin: 2px 4px;
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
  }
  .support-column[data-column="answered"] h2 b {
    color: var(--accent-readable, var(--accent));
  }
  .support-column-empty {
    margin: 6px 4px;
    color: var(--muted);
    font-size: 12px;
  }
</style>
