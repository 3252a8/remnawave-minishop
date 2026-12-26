import type { TicketMessageButtonLike } from "$components/patterns/webapp/types";
import type { components } from "$lib/api/openapi.generated";

import { withRoutePrefix } from "../routes.js";
import type {
  ApiClient,
  PostPayload,
  SupportTicketsListPath,
  SupportTicketCreateResponse,
  SupportTicketDetailResponse,
  SupportTicketReadResponse,
  SupportTicketReplyResponse,
  SupportTicketTypingResponse,
  SupportTicketsResponse,
} from "../publicApi";
import {
  buildSupportTicketsPath,
  buildSupportTicketMessagesPath,
  buildSupportTicketEmojiPath,
  buildSupportTicketPath,
  buildSupportTicketReadPath,
  buildSupportTicketTypingPath,
  buildSupportUnreadPath,
} from "../publicApi";
import { unwrap } from "../publicApi";
import { createSupportTypingHeartbeat } from "../supportTyping.js";
import { messageRequestBody } from "$lib/messageImage";
import { isCustomEmojiId } from "$lib/richtext/customEmoji";
import { isMaintenanceFailure } from "../maintenance";
import type { PluginSupportCategory } from "../supportCategories";

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type TicketRecord = Record<string, unknown> & {
  priority?: string;
  status?: string;
  subject?: string;
  ticket_id?: number;
  unread_user_count?: number;
};
type MessageRecord = Record<string, unknown> & {
  author_name?: string;
  author_role?: string;
  body?: string;
  body_format?: string;
  buttons?: TicketMessageButtonLike[];
  created_at?: string;
  is_internal_note?: boolean;
  image_id?: string | null;
  image_ids?: string[];
  message_id?: number;
  read_by_admin_at?: string | null;
  read_by_user_at?: string | null;
};
type CountsRecord = {
  active: number;
  closed: number;
  awaiting_admin: number;
  awaiting_user: number;
  open: number;
  total: number;
};
type SupportListResult = SupportTicketsResponse | { ok: false; error: "maintenance_mode" };
export type SupportPayment = components["schemas"]["SupportPaymentOut"];
export type SupportState = {
  tickets: TicketRecord[];
  pluginCategories: PluginSupportCategory[];
  openedTicketId: number | null;
  openedTicket: TicketRecord | null;
  messages: MessageRecord[];
  peerTyping: boolean;
  unreadCount: number;
  unreadLoaded: boolean;
  unreadLoading: boolean;
  counts: CountsRecord;
  loading: boolean;
  /** Filter the held `tickets` belong to; empty until a list request has succeeded. */
  loadedFilter: string;
  detailLoading: boolean;
  /** The last attempt to open the ticket failed for a reason other than "not found". */
  detailLoadFailed: boolean;
  sending: boolean;
  creating: boolean;
  statusFilter: string;
  polling: boolean;
};
export type SupportStore = SupportState & {
  loadPaymentOptions(): Promise<SupportPayment[]>;
  loadImage(url: string): Promise<Blob>;
  loadCustomEmojiMedia(ticketId: string | number, id: string, signal: AbortSignal): Promise<Blob>;
  loadList(options?: LoadListOptions): Promise<SupportListResult>;
  hydrateUnread(value: unknown): void;
  createTicket(
    payload: PostPayload<"/api/support/tickets">,
    image?: File | File[] | null
  ): Promise<TicketRecord | null>;
  openTicket(ticketId: number | string, opts?: TicketViewOptions): Promise<void>;
  closeTicketView(opts?: TicketViewOptions): void;
  sendReply(body: string, image?: File | File[] | null): Promise<boolean>;
  notifyTyping(typing: boolean): void;
  markRead(ticketId?: number | null, options?: RefreshUnreadOptions): Promise<void>;
  refreshUnread(options?: RefreshUnreadOptions): Promise<unknown>;
  setStatusFilter(status: string): void;
  setActive(active: boolean): void;
  startPolling(options?: StartPollingOptions): void;
  closePolling(): void;
};
type LoadListOptions = {
  force?: boolean;
  silent?: boolean;
  showLoading?: boolean;
};
type TicketViewOptions = {
  skipPush?: boolean;
};
type RefreshUnreadOptions = {
  silent?: boolean;
  countEmpty?: boolean;
};
type StartPollingOptions = {
  includeList?: boolean;
};

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function arrayRecords(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((item) => item && typeof item === "object") : [];
}

function countsRecord(value: unknown, fallback: CountsRecord): CountsRecord {
  // The API groups by status and omits the empty ones, so a missing key means zero. Falling back
  // to the previous value would pin a tab badge at its last non-zero count forever.
  if (!value || typeof value !== "object") return fallback;
  const record = value as Record<string, unknown>;
  return {
    active: Number(record.active ?? 0),
    closed: Number(record.closed ?? 0),
    awaiting_admin: Number(record.awaiting_admin ?? 0),
    awaiting_user: Number(record.awaiting_user ?? 0),
    open: Number(record.open ?? 0),
    total: Number(record.total ?? 0),
  };
}

function stringField(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function supportErrorMessage(error: unknown, t: Translate, fallbackKey: string): string {
  // A rejected 4xx envelope is thrown as is; 5xx and 429 replies (the rate limits) arrive as
  // an Error that keeps the envelope in `payload`. A network failure has no envelope.
  const payload = error instanceof Error ? asRecord(asRecord(error).payload) : asRecord(error);
  const code = stringField(payload.error);
  const keys: Record<string, string> = {
    animated_image: "wa_message_image_animated",
    too_many_support_images: "wa_support_images_too_many",
    images_too_large: "wa_support_images_too_large",
    empty_image: "wa_message_image_invalid",
    image_dimensions: "wa_message_image_dimensions",
    image_too_large: "wa_message_image_too_large",
    invalid_image: "wa_message_image_invalid",
    payload_too_large: "wa_message_image_too_large",
    support_image_rate_limited: "wa_support_image_rate_limited",
    support_message_rate_limited: "wa_support_message_rate_limited",
    ticket_rate_limited: "wa_support_ticket_rate_limited",
    support_payment_unavailable: "wa_support_payment_unavailable",
    unsupported_image: "wa_message_image_invalid_type",
  };
  return keys[code] ? t(keys[code]) : stringField(payload.message) || t(fallbackKey);
}

export function createSupportStore({
  api,
  apiBlob,
  t,
  showToast,
  routePrefix = "",
}: {
  api: ApiClient["api"];
  apiBlob: ApiClient["apiBlob"];
  t: Translate;
  showToast: (message: string) => void;
  routePrefix?: string;
}) {
  const OPEN_TICKET_POLL_MS = 3_000;
  const ACTIVE_POLL_MS = 8_000;
  const BACKGROUND_POLL_MS = 45_000;
  const IDLE_POLL_MS = 120_000;
  const PAUSED_POLL_MS = 300_000;
  const HIDDEN_POLL_MS = 300_000;
  const ERROR_POLL_MS = 90_000;
  const IDLE_AFTER_EMPTY_POLLS = 3;
  const PAUSE_AFTER_EMPTY_POLLS = 6;

  const state = $state<SupportStore>({
    tickets: [],
    pluginCategories: [],
    openedTicketId: null,
    openedTicket: null,
    messages: [],
    peerTyping: false,
    unreadCount: 0,
    unreadLoaded: false,
    unreadLoading: false,
    counts: { active: 0, closed: 0, awaiting_admin: 0, awaiting_user: 0, open: 0, total: 0 },
    loading: false,
    loadedFilter: "",
    detailLoading: false,
    detailLoadFailed: false,
    sending: false,
    creating: false,
    statusFilter: "active",
    polling: false,
    loadImage,
    loadCustomEmojiMedia,
    loadList,
    hydrateUnread,
    createTicket,
    loadPaymentOptions,
    openTicket,
    closeTicketView,
    sendReply,
    notifyTyping,
    markRead,
    refreshUnread,
    setStatusFilter,
    setActive,
    startPolling,
    closePolling,
  });

  let pollTimer: number | null = null;
  let pollingEnabled = false;
  let pollInFlight = false;
  let supportActive = false;
  let emptyUnreadPolls = 0;
  let lastUnreadCount = 0;
  let visibilityHandler: (() => void) | null = null;
  let resumeHandler: (() => void) | null = null;
  let listRequestSeq = 0;
  let listPromise: Promise<SupportListResult> | null = null;
  let listPromiseKey = "";
  let unreadPromise: Promise<unknown> | null = null;
  let lastFullDetailAt = 0;
  let unchangedTicketPolls = 0;

  function loadImage(url: string): Promise<Blob> {
    return apiBlob(url);
  }

  function loadCustomEmojiMedia(
    ticketId: string | number,
    id: string,
    signal: AbortSignal
  ): Promise<Blob> {
    if (!/^[1-9][0-9]*$/.test(String(ticketId)) || !isCustomEmojiId(id))
      return Promise.reject(new Error("invalid_custom_emoji"));
    return apiBlob(buildSupportTicketEmojiPath(ticketId, id), { signal });
  }

  function fetchTicketList(path: SupportTicketsListPath): Promise<SupportTicketsResponse> {
    return api(path) as Promise<SupportTicketsResponse>;
  }

  function fetchTicketDetail(
    id: number,
    afterMessageId?: number
  ): Promise<SupportTicketDetailResponse> {
    return api(buildSupportTicketPath(id, afterMessageId));
  }

  function postCreateTicket(
    payload: PostPayload<"/api/support/tickets">,
    image?: File | File[] | null
  ): Promise<SupportTicketCreateResponse> {
    return api(buildSupportTicketsPath(), {
      method: "POST",
      body: messageRequestBody(payload as unknown as Record<string, unknown>, image),
    }) as Promise<SupportTicketCreateResponse>;
  }

  function postTicketReply(
    id: number,
    payload: PostPayload<"/api/support/tickets/{id}/messages">,
    image?: File | File[] | null
  ): Promise<SupportTicketReplyResponse> {
    return api(buildSupportTicketMessagesPath(id), {
      method: "POST",
      body: messageRequestBody(payload as unknown as Record<string, unknown>, image),
    }) as Promise<SupportTicketReplyResponse>;
  }

  function postTicketRead(id: number): Promise<SupportTicketReadResponse> {
    return api(buildSupportTicketReadPath(id), {
      method: "POST",
      body: "{}",
    }) as Promise<SupportTicketReadResponse>;
  }

  function postTicketTyping(id: number, typing: boolean): Promise<SupportTicketTypingResponse> {
    return api(buildSupportTicketTypingPath(id), {
      method: "POST",
      body: JSON.stringify({ typing }),
    });
  }

  const typingHeartbeat = createSupportTypingHeartbeat({ send: postTicketTyping });

  function updateUnreadBackoff(value: unknown, countEmptyPoll = false) {
    const next = Math.max(0, Number(value || 0));
    if (countEmptyPoll && next === 0 && next === lastUnreadCount) emptyUnreadPolls += 1;
    else if (next > 0 || next !== lastUnreadCount) emptyUnreadPolls = 0;
    lastUnreadCount = next;
    return next;
  }

  function nextPollDelay() {
    if (supportActive) return ACTIVE_POLL_MS;
    if (lastUnreadCount > 0) return BACKGROUND_POLL_MS;
    if (emptyUnreadPolls >= PAUSE_AFTER_EMPTY_POLLS) return PAUSED_POLL_MS;
    if (emptyUnreadPolls >= IDLE_AFTER_EMPTY_POLLS) return IDLE_POLL_MS;
    return BACKGROUND_POLL_MS;
  }

  function getSnapshot(): SupportState {
    return state;
  }

  function activePollDelay() {
    return currentOpenedTicketId() && unchangedTicketPolls < 3
      ? OPEN_TICKET_POLL_MS
      : ACTIVE_POLL_MS;
  }

  function clearPollTimer() {
    if (!pollTimer) return;
    if (typeof window !== "undefined") window.clearTimeout(pollTimer);
    pollTimer = null;
  }

  function schedulePoll(delayMs = nextPollDelay()) {
    if (!pollingEnabled || typeof window === "undefined") return;
    clearPollTimer();
    pollTimer = window.setTimeout(runPollTick, Math.max(0, Number(delayMs) || 0));
  }

  function currentOpenedTicketId() {
    return getSnapshot()?.openedTicketId || null;
  }

  function hydrateUnread(value: unknown) {
    const next = updateUnreadBackoff(value);
    state.unreadCount = next;
    state.unreadLoaded = true;
    state.unreadLoading = false;
  }

  async function loadList(options: LoadListOptions = {}): Promise<SupportListResult> {
    const filter = state.statusFilter;
    const hasTickets = Boolean(state.tickets?.length);
    const requestKey = filter || "all";
    if (!options.force && listPromise && listPromiseKey === requestKey) return listPromise;

    const requestId = ++listRequestSeq;
    const showLoading = !options.silent && (options.showLoading || !hasTickets);
    if (showLoading) state.loading = true;

    let promise: Promise<SupportListResult>;
    promise = (async (): Promise<SupportListResult> => {
      try {
        const params = new URLSearchParams({ limit: "50", offset: "0" });
        if (filter && filter !== "all") params.set("status", filter);
        const res = await fetchTicketList(buildSupportTicketsPath(params));
        if (requestId !== listRequestSeq) return res;
        if (res?.ok) {
          const payload = unwrap(res);
          state.tickets = arrayRecords(payload.tickets) as TicketRecord[];
          state.pluginCategories = payload.plugin_categories ?? [];
          state.counts = countsRecord(payload.counts, state.counts);
          state.loadedFilter = requestKey;
        } else if (asRecord(res).error) {
          showToast(stringField(asRecord(res).message) || stringField(asRecord(res).error));
        }
        return res;
      } catch (error) {
        if (isMaintenanceFailure(error)) return { ok: false, error: "maintenance_mode" };
        throw error;
      } finally {
        if (requestId === listRequestSeq) {
          if (state.loading) state.loading = false;
        }
        if (requestId === listRequestSeq && listPromiseKey === requestKey) {
          listPromise = null;
          listPromiseKey = "";
        }
      }
    })();

    listPromise = promise;
    listPromiseKey = requestKey;
    return promise;
  }

  async function refreshCurrentTicket(ticketId: number | string | null) {
    const id = Number(ticketId);
    if (!id) return;
    const incremental = Date.now() - lastFullDetailAt < 30000;
    const cursor = incremental
      ? Math.max(0, ...state.messages.map((message) => Number(message.message_id || 0)))
      : undefined;
    {
      const res = await fetchTicketDetail(id, cursor);
      if (res?.ok) {
        const payload = unwrap(res);
        const ticket = asRecord(payload.ticket) as TicketRecord;
        if (state.openedTicketId === id) {
          state.openedTicket = ticket;
          state.detailLoadFailed = false;
          const messages = arrayRecords(payload.messages) as MessageRecord[];
          const delta = incremental && payload.incremental === true;
          const changed =
            messages.length > 0 ||
            Boolean(payload.peer_typing) ||
            Number(ticket.unread_user_count || 0) > 0;
          unchangedTicketPolls = delta && !changed ? unchangedTicketPolls + 1 : 0;
          if (delta) {
            const merged = new Map(state.messages.map((message) => [message.message_id, message]));
            for (const message of messages) merged.set(message.message_id, message);
            state.messages = [...merged.values()];
          } else {
            state.messages = messages;
            lastFullDetailAt = Date.now();
          }
          state.peerTyping = Boolean(payload.peer_typing);
          if (typeof payload.unread === "number") hydrateUnread(payload.unread);
          else await refreshUnread({ silent: true });
        }
        if (currentOpenedTicketId() === id && Number(ticket.unread_user_count || 0) > 0) {
          await markRead(id, { silent: true });
        }
      }
      return res;
    }
  }

  async function loadPaymentOptions(): Promise<SupportPayment[]> {
    return unwrap(await api("/support/payment-options")).items;
  }

  async function createTicket(
    payload: PostPayload<"/api/support/tickets">,
    image: File | File[] | null = null
  ) {
    state.creating = true;
    try {
      const res = await postCreateTicket(payload, image);
      if (!res?.ok) throw res;
      const responsePayload = unwrap(res);
      const ticket = asRecord(responsePayload.ticket) as TicketRecord;
      state.statusFilter = "active";
      await loadList({ silent: true, force: true });
      await openTicket(ticket.ticket_id || 0);
      return ticket;
    } catch (error: unknown) {
      showToast(supportErrorMessage(error, t, "wa_support_create_failed"));
      return null;
    } finally {
      state.creating = false;
    }
  }

  function markDetailLoadFailed(id: number) {
    if (state.openedTicketId !== id) return;
    state.detailLoadFailed = true;
    // The held conversation stays on screen: say that it could not be refreshed.
    if (state.openedTicket) showToast(t("wa_support_ticket_load_failed"));
  }

  async function openTicket(ticketId: number | string, opts: TicketViewOptions = {}) {
    const id = Number(ticketId);
    if (!id) return;
    lastFullDetailAt = Date.now();
    unchangedTicketPolls = 0;
    if (state.openedTicketId && state.openedTicketId !== id) typingHeartbeat.stop();
    const keepOpenedTicket = state.openedTicket?.ticket_id === id;
    state.openedTicketId = id;
    state.openedTicket = keepOpenedTicket ? state.openedTicket : null;
    state.messages = keepOpenedTicket ? state.messages : [];
    state.detailLoading = true;
    state.detailLoadFailed = false;
    if (!opts.skipPush && typeof window !== "undefined" && window.location.protocol !== "file:") {
      const target = withRoutePrefix(`/support/${id}`, routePrefix);
      if (window.location.pathname !== target) {
        window.history.pushState(
          null,
          "",
          `${target}${window.location.search}${window.location.hash}`
        );
      }
    }
    try {
      const res = await fetchTicketDetail(id);
      if (res?.ok) {
        const payload = unwrap(res);
        const ticket = asRecord(payload.ticket) as TicketRecord;
        if (state.openedTicketId === id) {
          state.openedTicket = ticket;
          state.messages = arrayRecords(payload.messages) as MessageRecord[];
          state.peerTyping = Boolean(payload.peer_typing);
        }
        if (currentOpenedTicketId() === id) await markRead(id);
      } else if (stringField(asRecord(res).error) === "not_found") {
        // A missing or foreign ticket answers 404 not_found.
        showToast(t("wa_support_not_found"));
      } else {
        // Any other refusal is a failed load, not a missing ticket: offer a retry.
        markDetailLoadFailed(id);
      }
    } catch (error) {
      if (isMaintenanceFailure(error)) return;
      // A network blip or a server error says nothing about the ticket itself.
      markDetailLoadFailed(id);
    } finally {
      if (state.openedTicketId === id) state.detailLoading = false;
      if (pollingEnabled) schedulePoll(activePollDelay());
    }
  }

  function closeTicketView(opts: TicketViewOptions = {}) {
    typingHeartbeat.stop();
    state.detailLoadFailed = false;
    state.openedTicketId = null;
    state.openedTicket = null;
    state.messages = [];
    state.peerTyping = false;
    if (!opts.skipPush && typeof window !== "undefined" && window.location.protocol !== "file:") {
      const supportPath = withRoutePrefix("/support", routePrefix);
      if (window.location.pathname.startsWith(`${supportPath}/`)) {
        window.history.pushState(
          null,
          "",
          `${supportPath}${window.location.search}${window.location.hash}`
        );
      }
    }
  }

  async function sendReply(body: string, image: File | File[] | null = null) {
    if (state.sending) return false;
    const ticketId = state.openedTicketId;
    state.sending = true;
    if (!ticketId) {
      state.sending = false;
      return false;
    }
    typingHeartbeat.stop(ticketId);
    try {
      const res = await postTicketReply(ticketId, { body, body_format: "html" }, image);
      if (!res?.ok) throw res;
      const payload = unwrap(res);
      if (state.openedTicketId === ticketId) {
        state.openedTicket = payload.ticket
          ? (asRecord(payload.ticket) as TicketRecord)
          : state.openedTicket;
        state.messages = payload.message
          ? [...state.messages, asRecord(payload.message) as MessageRecord]
          : state.messages;
      }
      void Promise.allSettled([
        refreshUnread({ silent: true }),
        loadList({ silent: true, force: true }),
      ]);
      return true;
    } catch (error: unknown) {
      showToast(supportErrorMessage(error, t, "wa_support_send_failed"));
      return false;
    } finally {
      state.sending = false;
    }
  }

  function notifyTyping(typing: boolean) {
    const ticketId = currentOpenedTicketId();
    const status = String(state.openedTicket?.status || "");
    if (!typing || !ticketId || ["resolved", "closed"].includes(status)) {
      typingHeartbeat.stop(ticketId || undefined);
      return;
    }
    typingHeartbeat.pulse(ticketId);
  }

  async function markRead(ticketId: number | null = null, options: RefreshUnreadOptions = {}) {
    const id =
      ticketId ||
      (() => {
        return currentOpenedTicketId();
      })();
    if (!id) return;
    const response = await postTicketRead(id);
    if (response?.ok) {
      unwrap(response);
      if (
        state.openedTicket?.ticket_id === id &&
        Number(state.openedTicket.unread_user_count || 0)
      ) {
        state.openedTicket = { ...state.openedTicket, unread_user_count: 0 };
      }
      if (
        state.tickets.some((item) => item.ticket_id === id && Number(item.unread_user_count || 0))
      ) {
        state.tickets = state.tickets.map((item) =>
          item.ticket_id === id ? { ...item, unread_user_count: 0 } : item
        );
      }
    }
    await refreshUnread({ silent: options.silent === true });
  }

  async function refreshUnread(options: RefreshUnreadOptions = {}) {
    if (unreadPromise) return unreadPromise;
    const silent = options.silent === true;
    if (!silent) state.unreadLoading = true;
    unreadPromise = (async () => {
      try {
        const res = await api(buildSupportUnreadPath());
        if (res?.ok) {
          const payload = unwrap(res);
          const unreadCount = updateUnreadBackoff(payload.unread, options.countEmpty === true);
          state.unreadCount = unreadCount;
          state.unreadLoaded = true;
        }
        return res;
      } catch (error) {
        if (isMaintenanceFailure(error)) return { ok: false, error: "maintenance_mode" };
        throw error;
      } finally {
        if (!silent) state.unreadLoading = false;
        unreadPromise = null;
      }
    })();
    return unreadPromise;
  }

  function setStatusFilter(status: string) {
    state.statusFilter = status || "all";
    loadList({ force: true, showLoading: true });
  }

  async function runPollTick() {
    pollTimer = null;
    if (!pollingEnabled || typeof document === "undefined") return;
    if (document.visibilityState !== "visible") {
      schedulePoll(HIDDEN_POLL_MS);
      return;
    }
    if (pollInFlight) {
      schedulePoll(ACTIVE_POLL_MS);
      return;
    }

    pollInFlight = true;
    let failed = false;
    try {
      const opened = supportActive ? currentOpenedTicketId() : null;
      if (opened) await refreshCurrentTicket(opened);
      else {
        await refreshUnread({ silent: true, countEmpty: true });
        if (supportActive) await loadList({ silent: true });
      }
    } catch (_error) {
      failed = true;
    } finally {
      pollInFlight = false;
      if (pollingEnabled) {
        schedulePoll(failed ? ERROR_POLL_MS : supportActive ? activePollDelay() : nextPollDelay());
      }
    }
  }

  function setActive(active: boolean) {
    const next = Boolean(active);
    if (supportActive === next) return;
    supportActive = next;
    if (supportActive) emptyUnreadPolls = 0;
    if (pollingEnabled) schedulePoll(supportActive ? 0 : nextPollDelay());
  }

  function startPolling(options: StartPollingOptions = {}) {
    const includeList = options.includeList !== false;
    if (typeof window === "undefined") return;
    pollingEnabled = true;
    if (includeList) supportActive = true;
    if (!state.polling) state.polling = true;
    if (!visibilityHandler && typeof document !== "undefined") {
      visibilityHandler = () => {
        if (!pollingEnabled) return;
        if (document.visibilityState === "visible") {
          emptyUnreadPolls = 0;
          schedulePoll(0);
        } else {
          schedulePoll(HIDDEN_POLL_MS);
        }
      };
      document.addEventListener("visibilitychange", visibilityHandler);
    }
    if (!resumeHandler) {
      resumeHandler = () => {
        if (!pollingEnabled) return;
        if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
        emptyUnreadPolls = 0;
        schedulePoll(0);
      };
      window.addEventListener("focus", resumeHandler);
      window.addEventListener("pageshow", resumeHandler);
    }
    if (!pollTimer && !pollInFlight) {
      schedulePoll(supportActive ? 0 : nextPollDelay());
    } else if (supportActive) {
      schedulePoll(activePollDelay());
    }
  }

  function stopVisibilityListener() {
    if (!visibilityHandler || typeof document === "undefined") return;
    document.removeEventListener("visibilitychange", visibilityHandler);
    visibilityHandler = null;
  }

  function stopResumeListeners() {
    if (!resumeHandler || typeof window === "undefined") return;
    window.removeEventListener("focus", resumeHandler);
    window.removeEventListener("pageshow", resumeHandler);
    resumeHandler = null;
  }

  function closePolling() {
    pollingEnabled = false;
    supportActive = false;
    pollInFlight = false;
    emptyUnreadPolls = 0;
    clearPollTimer();
    stopVisibilityListener();
    stopResumeListeners();
    typingHeartbeat.stop();
    if (state.polling) state.polling = false;
  }

  return state;
}
