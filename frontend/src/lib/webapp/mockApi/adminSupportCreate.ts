import type { DemoAdminUser, DemoRecord, DemoTicket } from "./dataset";
import { jsonBody } from "../demoMockRuntime.js";

function parseMultipartValue(value: string): unknown {
  try {
    return JSON.parse(value);
  } catch {
    return value;
  }
}

function parseCreateBody(options: RequestInit): DemoRecord {
  const raw = options?.body;
  if (typeof FormData !== "undefined" && raw instanceof FormData) {
    const parsed: DemoRecord = {};
    for (const [key, value] of raw.entries()) {
      const name = key.trim();
      if (!name || name === "image" || typeof value !== "string") continue;
      parsed[name] = parseMultipartValue(value);
    }
    return parsed;
  }
  return jsonBody(options);
}

function hasUploadedImages(options: RequestInit): boolean {
  const raw = options?.body;
  return (
    typeof FormData !== "undefined" && raw instanceof FormData && raw.getAll("image").length > 0
  );
}

export function createDemoAdminSupportTickets({
  options,
  tickets,
  messagesByTicket,
  users,
  actorUserId,
  clone,
  decorateTicket = (ticket) => ticket,
}: {
  options: RequestInit;
  tickets: DemoTicket[];
  messagesByTicket: Record<string, DemoRecord[]> | Record<number, DemoRecord[]>;
  users: readonly DemoAdminUser[];
  actorUserId: number;
  clone: <T>(value: T) => T;
  decorateTicket?: (ticket: DemoTicket) => DemoTicket;
}): DemoRecord {
  const body = parseCreateBody(options);
  const rawUserIds = Array.isArray(body.user_ids)
    ? body.user_ids.map((id) => Number(id)).filter((id) => Number.isFinite(id))
    : [];
  const targets = Array.isArray(body.targets)
    ? body.targets.map((value) => String(value || "").trim()).filter(Boolean)
    : [];
  if (!rawUserIds.length && !targets.length) {
    return { ok: false, error: "recipients_required" };
  }
  const subject = String(body.subject || "").trim();
  const messageBody = String(body.body || "").trim();
  if (!subject || (!messageBody && !hasUploadedImages(options))) {
    return { ok: false, error: "empty_text" };
  }

  const usersById = new Map<number, DemoAdminUser>(
    users.map((user) => [Number(user.user_id || user.id || 0), user])
  );
  const recipients: DemoAdminUser[] = [];
  const seen = new Set<number>();
  for (const id of rawUserIds) {
    const found = usersById.get(id);
    if (!found || seen.has(id)) continue;
    seen.add(id);
    recipients.push(found);
  }
  if (targets.length) {
    for (const user of users.slice(0, 3)) {
      const id = Number(user.user_id || user.id || 0);
      if (!id || seen.has(id)) continue;
      seen.add(id);
      recipients.push(user);
    }
  }
  if (!recipients.length) {
    return { ok: false, error: "no_recipients" };
  }

  const now = new Date().toISOString();
  const maxId = tickets.reduce((acc, item) => Math.max(acc, Number(item.ticket_id || 0)), 4900);
  const created: DemoTicket[] = [];
  for (const [index, user] of recipients.entries()) {
    const ticketId = maxId + index + 1;
    const userId = Number(user.user_id || user.id || 0);
    const ticket: DemoTicket = {
      ticket_id: ticketId,
      user_id: userId,
      subject,
      category: String(body.category || "other"),
      priority: String(body.priority || "normal"),
      status: "awaiting_user",
      assigned_admin_id: actorUserId,
      unread_user_count: 1,
      unread_admin_count: 0,
      last_message_at: now,
      last_message_role: "admin",
      created_at: now,
      updated_at: now,
      user,
    };
    tickets.unshift(ticket);
    (messagesByTicket as Record<string, DemoRecord[]>)[String(ticketId)] = [
      {
        message_id: Date.now() + index,
        ticket_id: ticketId,
        author_role: "admin",
        author_user_id: actorUserId,
        author_name: "Support",
        body: messageBody,
        body_format: body.body_format === "html" ? "html" : "text",
        buttons: [],
        is_internal_note: false,
        created_at: now,
        read_by_user_at: null,
        read_by_admin_at: now,
      },
    ];
    created.push(ticket);
  }

  return {
    ok: true,
    created_count: created.length,
    ticket: created.length === 1 ? clone(decorateTicket(created[0])) : null,
    ticket_ids: created.map((item) => Number(item.ticket_id)),
  };
}
