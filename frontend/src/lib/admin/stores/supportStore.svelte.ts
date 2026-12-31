import type { components } from "../../api/openapi.generated";
import {
  unwrap,
  type ApiClient,
  buildAdminSupportStatsPath,
  buildAdminSupportPath,
  buildAdminSupportTicketMessagesPath,
  buildAdminSupportTicketPath,
  buildAdminSupportTicketReadPath,
  buildAdminSupportTicketTypingPath,
  buildAdminSupportTicketsPath,
} from "../../webapp/publicApi";
import { withRoutePrefix } from "../../webapp/routes.js";
import { createSupportTypingHeartbeat } from "../../webapp/supportTyping.js";
import { messageRequestBody } from "$lib/messageImage";
import { adminErrorMessage } from "../errors.js";
import { defineRawStateProperty } from "./rawStateProperty";
import { snapshotForPayload } from "./snapshotForPayload.svelte";
import { isCustomEmojiId } from "$lib/richtext/customEmoji";
import { buildTelegramEmojiMediaPath } from "$lib/telegramEmoji/paths";
import type { CustomEmojiMediaLoader } from "$lib/richtext/types";
import type { PluginSupportCategory } from "$lib/webapp/supportCategories";

type AdminApi = ApiClient["api"];
type AdminApiBlob = ApiClient["apiBlob"];
type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type TicketId = number | string;
type TicketViewOptions = { skipPush?: boolean };
type LoadListOptions = { silent?: boolean };
type TicketPatch = Partial<components["schemas"]["AdminTicketPatchPayload"]>;
type TicketReplyPayload = components["schemas"]["AdminTicketReplyPayload"];
type TicketCreatePayload = components["schemas"]["AdminTicketCreatePayload"];
export type SupportReplyButton = components["schemas"]["AdminBroadcastButtonBody"];
export type SendReplyOptions = {
  bodyFormat?: TicketReplyPayload["body_format"];
  buttons?: SupportReplyButton[];
  image?: File | File[] | null;
};
export type CreateTicketsOptions = {
  user_ids?: number[];
  targets?: string[];
  subject: string;
  category: string;
  priority: NonNullable<TicketCreatePayload["priority"]>;
  body: string;
  bodyFormat?: TicketCreatePayload["body_format"];
  buttons?: SupportReplyButton[];
  image?: File | File[] | null;
};
export type AdminSupportTicketsCreateResult = components["schemas"]["AdminSupportTicketsCreateOut"];
type BaseSupportTicket = components["schemas"]["SupportTicketOut"];
type AdminSupportTicket = components["schemas"]["AdminSupportTicketOut"];
type AdminSupportUser = components["schemas"]["AdminSupportUserOut"];
type AdminSupportUserSnapshot = components["schemas"]["AdminSupportUserSnapshotOut"];
export type SupportStats = components["schemas"]["AdminSupportStatsOut"];

export type SupportFilters = {
  status: string;
  priority: string;
  category: string;
  search: string;
  sort: string;
};

export type SupportUser = Partial<AdminSupportUser & AdminSupportUserSnapshot> &
  Record<string, unknown>;

export type SupportTicket = BaseSupportTicket & {
  user?: AdminSupportTicket["user"] | SupportUser;
  help_article?: AdminSupportTicket["help_article"];
};

export type SupportMessage = components["schemas"]["AdminSupportMessageOut"];

export type AdminSupportState = {
  tickets: SupportTicket[];
  pluginCategories: PluginSupportCategory[];
  stats: SupportStats;
  filters: SupportFilters;
  loading: boolean;
  openedTicketId: number | null;
  openedTicket: SupportTicket | null;
  messages: SupportMessage[];
  peerTyping: boolean;
  userSnapshot: SupportUser | null;
  detailLoading: boolean;
  sending: boolean;
  creating: boolean;
  composerInternalNote: boolean;
};

type RawSupportState = Pick<AdminSupportState, "tickets" | "messages">;
type ProxiedSupportState = Omit<AdminSupportState, keyof RawSupportState>;

type AdminSupportStoreOptions = {
  api: AdminApi;
  apiBlob: AdminApiBlob;
  onToast: ToastFn;
  at: TranslateFn;
  routePrefix?: string;
};

export type AdminSupportStore = AdminSupportState & {
  loadImage(url: string): Promise<Blob>;
  loadCustomEmojiMedia: CustomEmojiMediaLoader;
  setActive(section: string): void;
  loadStats(afterMutation?: boolean): Promise<void>;
  loadList(options?: LoadListOptions): Promise<void>;
  openTicket(ticketId: TicketId, opts?: TicketViewOptions): Promise<void>;
  closeTicketView(opts?: TicketViewOptions): void;
  createTickets(options: CreateTicketsOptions): Promise<AdminSupportTicketsCreateResult | null>;
  sendReply(body: string, options?: SendReplyOptions): Promise<boolean | undefined>;
  notifyTyping(typing: boolean): void;
  patchTicket(updates: TicketPatch): Promise<void>;
  closeTicket(): void;
  toggleInternalNote(): void;
  setFilter(key: keyof SupportFilters, value: string): void;
  setStatusView(status: string): void;
  startStatsPolling(): void;
  stopStatsPolling(): void;
};

function asTicket(value: unknown): SupportTicket | null {
  return value && typeof value === "object" ? (value as SupportTicket) : null;
}

function asTickets(value: unknown): SupportTicket[] {
  return Array.isArray(value) ? value.filter(Boolean).map((item) => item as SupportTicket) : [];
}

function asMessages(value: unknown): SupportMessage[] {
  return Array.isArray(value) ? value.filter(Boolean).map((item) => item as SupportMessage) : [];
}

function asUser(value: unknown): SupportUser | null {
  return value && typeof value === "object" ? (value as SupportUser) : null;
}

function asStats(value: unknown, fallback: SupportStats): SupportStats {
  const record = value && typeof value === "object" ? (value as Record<string, unknown>) : {};
  return {
    partner_attention_total: Number(
      record.partner_attention_total ?? fallback.partner_attention_total ?? 0
    ),
    active: Number(record.active ?? fallback.active ?? 0),
    closed: Number(record.closed ?? fallback.closed ?? 0),
    open: Number(record.open ?? fallback.open ?? 0),
    awaiting_user: Number(record.awaiting_user ?? fallback.awaiting_user ?? 0),
    awaiting_admin: Number(record.awaiting_admin ?? fallback.awaiting_admin ?? 0),
    total: Number(record.total ?? fallback.total ?? 0),
    total_unread_admin: Number(record.total_unread_admin ?? fallback.total_unread_admin ?? 0),
    unread_by_status: (record.unread_by_status ??
      fallback.unread_by_status ??
      {}) as SupportStats["unread_by_status"],
  };
}

function mergeTicket(
  current: SupportTicket | null,
  incoming: BaseSupportTicket | SupportTicket
): SupportTicket {
  const existingUser = current?.user;
  const incomingUser = "user" in incoming ? incoming.user : undefined;
  return {
    ...(current || incoming),
    ...incoming,
    user: incomingUser || existingUser,
  } as SupportTicket;
}

function mergeTicketValue(current: SupportTicket | null, value: unknown): SupportTicket | null {
  const incoming = asTicket(value);
  return incoming ? mergeTicket(current, incoming) : current;
}

export function createAdminSupportStore({
  api,
  apiBlob,
  onToast,
  at,
  routePrefix = "",
}: AdminSupportStoreOptions): AdminSupportStore {
  const OPEN_TICKET_POLL_MS = 3_000;
  const STATS_POLL_MS = 30_000;
  const HIDDEN_POLL_MS = 300_000;
  const ERROR_POLL_MS = 90_000;

  let tickets = $state.raw<SupportTicket[]>([]);
  let messages = $state.raw<SupportMessage[]>([]);
  const state = $state<ProxiedSupportState>({
    pluginCategories: [],
    stats: {
      partner_attention_total: 0,
      active: 0,
      closed: 0,
      open: 0,
      awaiting_user: 0,
      awaiting_admin: 0,
      total: 0,
      total_unread_admin: 0,
      unread_by_status: {},
    },
    filters: {
      status: "active",
      priority: "",
      category: "",
      search: "",
      sort: "importance_desc",
    },
    loading: false,
    openedTicketId: null,
    openedTicket: null,
    userSnapshot: null,
    peerTyping: false,
    detailLoading: false,
    sending: false,
    creating: false,
    composerInternalNote: false,
  });
  const store = Object.create(state) as AdminSupportStore;
  defineRawStateProperty(store, "tickets", {
    get: () => tickets,
    set: (value) => {
      tickets = value;
    },
  });
  defineRawStateProperty(store, "messages", {
    get: () => messages,
    set: (value) => {
      messages = value;
    },
  });

  let statsPollTimer: number | null = null;
  let statsInFlight: Promise<void> | null = null;
  let ticketPollTimer: number | null = null;
  let ticketPollInFlight = false;
  let visibilityHandler: (() => void) | null = null;
  let resumeHandler: (() => void) | null = null;
  let active = "stats";

  function setActive(section: string) {
    active = section;
  }

  function loadImage(url: string): Promise<Blob> {
    return apiBlob(url);
  }

  function loadCustomEmojiMedia(id: string, signal: AbortSignal): Promise<Blob> {
    if (!isCustomEmojiId(id)) return Promise.reject(new Error("invalid_custom_emoji"));
    return apiBlob(buildTelegramEmojiMediaPath(id), { signal });
  }

  function getSnapshot() {
    return snapshotForPayload({
      tickets,
      pluginCategories: state.pluginCategories,
      stats: state.stats,
      filters: state.filters,
      loading: state.loading,
      openedTicketId: state.openedTicketId,
      openedTicket: state.openedTicket,
      messages,
      userSnapshot: state.userSnapshot,
      peerTyping: state.peerTyping,
      detailLoading: state.detailLoading,
      sending: state.sending,
      creating: state.creating,
      composerInternalNote: state.composerInternalNote,
    });
  }

  function updateState(updater: (snapshot: AdminSupportState) => AdminSupportState): void {
    const current = getSnapshot();
    const next = updater(current);
    if (next === current) return;
    const { tickets: nextTickets, messages: nextMessages, ...nextState } = next;
    tickets = nextTickets;
    messages = nextMessages;
    Object.assign(state, nextState);
  }

  function currentOpenedTicketId() {
    return getSnapshot()?.openedTicketId || null;
  }

  function postTicketTyping(ticketId: number, typing: boolean) {
    return api(buildAdminSupportTicketTypingPath(ticketId), {
      method: "POST",
      body: JSON.stringify({ typing }),
    });
  }

  const typingHeartbeat = createSupportTypingHeartbeat({ send: postTicketTyping });

  function lastMessageId(messages: SupportMessage[]) {
    const list = Array.isArray(messages) ? messages : [];
    return Number(list.at(-1)?.message_id || 0);
  }

  function pushTicketPath(ticketId: number | null) {
    if (typeof window === "undefined" || window.location.protocol === "file:") return;
    if (active !== "support") return;
    const target = withRoutePrefix(buildAdminSupportPath(ticketId), routePrefix);
    if (window.location.pathname !== target) {
      window.history.pushState(
        null,
        "",
        `${target}${window.location.search}${window.location.hash}`
      );
    }
  }

  function loadStats(afterMutation = false): Promise<void> {
    if (statsInFlight) {
      // A read already in flight may have taken its snapshot before the mutation.
      return afterMutation
        ? statsInFlight.then(
            () => loadStats(),
            () => loadStats()
          )
        : statsInFlight;
    }
    const refresh = async () => {
      const res = await api(`${buildAdminSupportStatsPath()}?include_partner_attention=1`);
      if (res?.ok) state.stats = asStats(unwrap(res).stats, state.stats);
    };
    statsInFlight = refresh().finally(() => {
      statsInFlight = null;
    });
    return statsInFlight;
  }

  function pollStats() {
    if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
    void loadStats().catch(() => {});
  }

  let listSeq = 0;
  let patchSeq = 0;
  async function loadList(options: LoadListOptions = {}) {
    const seq = ++listSeq;
    const silent = options.silent === true;
    if (!silent) updateState((s) => ({ ...s, loading: true }));
    let filters;
    filters = getSnapshot()?.filters;
    try {
      const params = new URLSearchParams({ limit: "50", offset: "0" });
      for (const [key, value] of Object.entries(filters || {})) {
        if (value) params.set(key, value);
      }
      const res = await api(buildAdminSupportTicketsPath(params));
      if (seq !== listSeq) return;
      if (res?.ok) {
        const payload = unwrap(res);
        updateState((s) => ({
          ...s,
          tickets: asTickets(payload.tickets),
          pluginCategories: payload.plugin_categories ?? [],
        }));
      } else onToast(adminErrorMessage(res, at));
    } finally {
      if (seq === listSeq) updateState((s) => ({ ...s, loading: false }));
    }
  }

  async function refreshCurrentTicket(ticketId: TicketId) {
    const id = Number(ticketId);
    if (!id) return null;
    const res = await api(buildAdminSupportTicketPath(id));
    if (!res?.ok) return res;
    const payload = unwrap(res);

    let shouldRefreshList = false;
    let shouldMarkRead = false;
    updateState((s) => {
      if (s.openedTicketId !== id) return s;
      const nextMessages = asMessages(payload.messages);
      shouldRefreshList =
        lastMessageId(nextMessages) !== lastMessageId(s.messages) ||
        asTicket(payload.ticket)?.status !== s.openedTicket?.status ||
        Number(asTicket(payload.ticket)?.unread_admin_count || 0) !==
          Number(s.openedTicket?.unread_admin_count || 0);
      shouldMarkRead = Number(asTicket(payload.ticket)?.unread_admin_count || 0) > 0;
      return {
        ...s,
        openedTicket: asTicket(payload.ticket),
        messages: nextMessages,
        userSnapshot: asUser(payload.user_snapshot),
        peerTyping: Boolean(payload.peer_typing),
      };
    });

    if (currentOpenedTicketId() !== id) return res;
    if (shouldMarkRead) {
      await api(buildAdminSupportTicketReadPath(id), { method: "POST", body: "{}" });
      await loadStats(true);
      shouldRefreshList = true;
    }
    if (shouldRefreshList) await loadList({ silent: true });
    return res;
  }

  async function openTicket(ticketId: TicketId, opts: TicketViewOptions = {}) {
    const id = Number(ticketId);
    if (!id) return;
    if (currentOpenedTicketId() && currentOpenedTicketId() !== id) typingHeartbeat.stop();
    updateState((s) => ({
      ...s,
      openedTicketId: id,
      composerInternalNote: s.openedTicketId === id && s.composerInternalNote,
      openedTicket: s.openedTicket?.ticket_id === id ? s.openedTicket : null,
      messages: s.openedTicket?.ticket_id === id ? s.messages : [],
      userSnapshot: s.openedTicket?.ticket_id === id ? s.userSnapshot : null,
      detailLoading: true,
    }));
    if (!opts.skipPush) pushTicketPath(id);
    try {
      const res = await api(buildAdminSupportTicketPath(id));
      if (res?.ok) {
        const payload = unwrap(res);
        updateState((s) =>
          s.openedTicketId === id
            ? {
                ...s,
                openedTicket: asTicket(payload.ticket),
                messages: asMessages(payload.messages),
                userSnapshot: asUser(payload.user_snapshot),
                peerTyping: Boolean(payload.peer_typing),
              }
            : s
        );
        if (currentOpenedTicketId() === id) {
          await api(buildAdminSupportTicketReadPath(id), { method: "POST", body: "{}" });
          await loadStats(true);
          await loadList({ silent: true });
          scheduleTicketPoll(OPEN_TICKET_POLL_MS);
        }
      } else onToast(adminErrorMessage(res, at, "not_found"));
    } finally {
      updateState((s) => (s.openedTicketId === id ? { ...s, detailLoading: false } : s));
    }
  }

  function closeTicketView(opts: TicketViewOptions = {}) {
    typingHeartbeat.stop();
    updateState((s) => ({
      ...s,
      openedTicketId: null,
      composerInternalNote: false,
      openedTicket: null,
      messages: [],
      userSnapshot: null,
      peerTyping: false,
    }));
    clearTicketPollTimer();
    if (!opts.skipPush) pushTicketPath(null);
  }

  async function createTickets(
    options: CreateTicketsOptions
  ): Promise<AdminSupportTicketsCreateResult | null> {
    if (getSnapshot().creating) return null;
    updateState((s) => ({ ...s, creating: true }));
    try {
      const payload: TicketCreatePayload = snapshotForPayload({
        user_ids: options.user_ids || [],
        targets: options.targets || [],
        subject: options.subject.trim(),
        category: options.category || "other",
        priority: options.priority || "normal",
        body: options.body,
        body_format: options.bodyFormat || "html",
        buttons: options.buttons || [],
      });
      const res = await api("/admin/support/tickets", {
        method: "POST",
        body: messageRequestBody(payload as unknown as Record<string, unknown>, options.image),
      });
      if (!res?.ok) throw res;
      const response = unwrap(res);
      if (!("created_count" in response)) throw new Error("Invalid create ticket response");
      const createdCount = Number(response.created_count || 0);
      if (createdCount === 1) {
        const createdId = response.ticket?.ticket_id ?? response.ticket_ids?.[0] ?? "";
        onToast(at("support_created_single", { id: createdId }, "Ticket #{id} created"));
      } else {
        onToast(at("support_created_group", { count: createdCount }, "Created tickets: {count}"));
      }
      await Promise.allSettled([loadList({ silent: true }), loadStats(true)]);
      return response;
    } catch (error) {
      onToast(
        adminErrorMessage(error, at, at("support_create_failed", {}, "Failed to create ticket"))
      );
      return null;
    } finally {
      updateState((s) => ({ ...s, creating: false }));
    }
  }

  async function sendReply(body: string, options: SendReplyOptions = {}) {
    const snapshot = getSnapshot();
    if (snapshot.sending) return false;
    const current = snapshot.openedTicketId;
    const internal = snapshot.composerInternalNote;
    updateState((s) => ({ ...s, sending: true }));
    if (!current) {
      updateState((s) => ({ ...s, sending: false }));
      return;
    }
    typingHeartbeat.stop(current);
    try {
      const payload: TicketReplyPayload = snapshotForPayload({
        body,
        body_format: options.bodyFormat || "text",
        // A note never leaves the panel, so it carries no customer buttons.
        buttons: internal ? [] : options.buttons || [],
        is_internal_note: internal,
      });
      const res = await api(buildAdminSupportTicketMessagesPath(current), {
        method: "POST",
        body: messageRequestBody(payload as unknown as Record<string, unknown>, options.image),
      });
      if (!res?.ok) throw res;
      const response = unwrap(res);
      updateState((s) =>
        s.openedTicketId === current
          ? {
              ...s,
              openedTicket: mergeTicketValue(s.openedTicket, response.ticket),
              messages: response.message ? [...s.messages, response.message] : s.messages,
            }
          : s
      );
      void Promise.allSettled([loadList({ silent: true }), loadStats(true)]);
      return true;
    } catch (error) {
      onToast(adminErrorMessage(error, at, at("support_send_failed", {}, "Send failed")));
      return false;
    } finally {
      updateState((s) => ({ ...s, sending: false }));
    }
  }

  function notifyTyping(typing: boolean) {
    const snapshot = getSnapshot();
    const ticketId = snapshot.openedTicketId;
    if (!typing || !ticketId || snapshot.composerInternalNote) {
      typingHeartbeat.stop(ticketId || undefined);
      return;
    }
    typingHeartbeat.pulse(ticketId);
  }

  async function patchTicket(updates: TicketPatch) {
    let current: number | null = null;
    updateState((s) => {
      current = s.openedTicketId;
      return s;
    });
    if (!current) return;
    const seq = ++patchSeq;
    const res = await api(buildAdminSupportTicketPath(current), {
      method: "PATCH",
      body: JSON.stringify(snapshotForPayload(updates)),
    });
    if (seq !== patchSeq || getSnapshot().openedTicketId !== current) {
      if (res?.ok) await Promise.allSettled([loadList({ silent: true }), loadStats(true)]);
      return;
    }
    if (res?.ok) {
      const payload = unwrap(res);
      updateState((s) => ({
        ...s,
        openedTicket: payload.ticket
          ? mergeTicket(s.openedTicket, asTicket(payload.ticket) || payload.ticket)
          : s.openedTicket,
      }));
      await loadList();
      await loadStats(true);
    } else onToast(adminErrorMessage(res, at, "update_failed"));
  }

  function closeTicket() {
    patchTicket({ status: "closed" });
  }

  function toggleInternalNote() {
    const nextInternal = !getSnapshot().composerInternalNote;
    updateState((s) => ({ ...s, composerInternalNote: nextInternal }));
    if (nextInternal) typingHeartbeat.stop(currentOpenedTicketId() || undefined);
  }

  function setFilter(key: keyof SupportFilters, value: string) {
    updateState((s) => ({ ...s, filters: { ...s.filters, [key]: value } }));
  }

  function setStatusView(status: string) {
    const filterStatus =
      status === "closed" || status === "awaiting_admin" || status === "awaiting_user"
        ? status
        : "active";
    updateState((s) => ({
      ...s,
      filters: {
        ...s.filters,
        status: filterStatus,
      },
    }));
    loadList();
  }

  function clearTicketPollTimer() {
    if (!ticketPollTimer || typeof window === "undefined") return;
    window.clearTimeout(ticketPollTimer);
    ticketPollTimer = null;
  }

  function scheduleTicketPoll(delayMs = OPEN_TICKET_POLL_MS) {
    if (typeof window === "undefined") return;
    clearTicketPollTimer();
    if (!currentOpenedTicketId()) return;
    ticketPollTimer = window.setTimeout(runTicketPoll, Math.max(0, Number(delayMs) || 0));
  }

  async function runTicketPoll() {
    ticketPollTimer = null;
    if (typeof document !== "undefined" && document.visibilityState !== "visible") {
      scheduleTicketPoll(HIDDEN_POLL_MS);
      return;
    }
    const ticketId = currentOpenedTicketId();
    if (!ticketId) return;
    if (ticketPollInFlight) {
      scheduleTicketPoll(OPEN_TICKET_POLL_MS);
      return;
    }

    ticketPollInFlight = true;
    let failed = false;
    try {
      const res = await refreshCurrentTicket(ticketId);
      if (res && !res.ok) failed = true;
    } catch (_error) {
      failed = true;
    } finally {
      ticketPollInFlight = false;
      if (currentOpenedTicketId()) {
        scheduleTicketPoll(failed ? ERROR_POLL_MS : OPEN_TICKET_POLL_MS);
      }
    }
  }

  function ensureRealtimeListeners() {
    if (typeof window === "undefined") return;
    if (!visibilityHandler && typeof document !== "undefined") {
      visibilityHandler = () => {
        if (document.visibilityState === "visible") {
          pollStats();
          scheduleTicketPoll(0);
        } else {
          scheduleTicketPoll(HIDDEN_POLL_MS);
        }
      };
      document.addEventListener("visibilitychange", visibilityHandler);
    }
    if (!resumeHandler) {
      resumeHandler = () => {
        if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
        pollStats();
        scheduleTicketPoll(0);
      };
      window.addEventListener("focus", resumeHandler);
      window.addEventListener("pageshow", resumeHandler);
    }
  }

  function stopRealtimeListeners() {
    if (visibilityHandler && typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", visibilityHandler);
      visibilityHandler = null;
    }
    if (resumeHandler && typeof window !== "undefined") {
      window.removeEventListener("focus", resumeHandler);
      window.removeEventListener("pageshow", resumeHandler);
      resumeHandler = null;
    }
  }

  function startStatsPolling() {
    if (typeof window === "undefined") return;
    ensureRealtimeListeners();
    if (statsPollTimer) return;
    pollStats();
    statsPollTimer = window.setInterval(pollStats, STATS_POLL_MS);
  }

  function stopStatsPolling() {
    if (statsPollTimer) window.clearInterval(statsPollTimer);
    statsPollTimer = null;
    clearTicketPollTimer();
    ticketPollInFlight = false;
    stopRealtimeListeners();
    typingHeartbeat.stop();
  }

  return Object.assign(store, {
    loadImage,
    loadCustomEmojiMedia,
    setActive,
    loadStats,
    loadList,
    openTicket,
    closeTicketView,
    createTickets,
    sendReply,
    notifyTyping,
    patchTicket,
    closeTicket,
    toggleInternalNote,
    setFilter,
    setStatusView,
    startStatsPolling,
    stopStatsPolling,
  });
}
