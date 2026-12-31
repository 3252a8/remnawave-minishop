import type { components } from "../api/openapi.generated";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type LogEntry = components["schemas"]["LogOut"];

/** Event groups the journal can be filtered by; the server owns what belongs to each. */
export const LOG_EVENT_GROUPS = [
  "bot",
  "cabinet",
  "payments",
  "messages",
  "support",
  "admin",
  "plugins",
] as const;
export type LogEventGroup = (typeof LOG_EVENT_GROUPS)[number];

/** Families whose tail is open-ended: what a person sent, pressed or a plugin reported. */
const FAMILIES = ["command", "callback", "message", "plugin", "webapp", "admin_api_token"];

/**
 * A readable name for a journal event. The stored code stays the source of truth, so an
 * event without a name (a newer plugin, an old import) is shown by its code.
 */
export function logEventName(code: LogEntry["event_type"], at: Translate): string {
  const event = String(code || "").trim();
  if (!event) return "—";
  const key = event
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "");
  const named = at(`log_event_${key}`, {}, "\0");
  if (named !== "\0") return named;
  const [family, name = "", ...rest] = event.split(":");
  return FAMILIES.includes(family)
    ? at(`log_event_${family}`, { name, event: rest.join(":") }, event)
    : event;
}
