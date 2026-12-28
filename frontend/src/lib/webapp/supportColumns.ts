/**
 * The columns of «Statuses», a theme's view of the list of requests (layout.support):
 * a request waits for the support's answer, was answered and waits for the customer, or
 * is closed — the same states `TicketStatusBadge` names.
 */
export const TICKET_COLUMNS = ["waiting", "answered", "closed"] as const;
export type TicketColumn = (typeof TICKET_COLUMNS)[number];

export function ticketColumn(status: unknown): TicketColumn {
  if (status === "closed" || status === "resolved") return "closed";
  if (status === "awaiting_user") return "answered";
  return "waiting";
}
