import { describe, expect, it, vi } from "vitest";

import type { ApiClient } from "../publicApi.js";
import { createSupportStore } from "./supportStore.js";
import { maintenanceFailure } from "../maintenance";

function makeSupportStore() {
  const api = vi.fn(async (path: string, _options?: RequestInit) => {
    if (path === "/support/tickets/7/messages") {
      return {
        ok: true,
        ticket: { ticket_id: 7, status: "awaiting_admin" },
        message: { message_id: 11, body: "Please help" },
      };
    }
    if (path === "/support/tickets/7/typing") return { ok: true };
    if (path === "/support/unread") return { ok: true, unread: 0 };
    return { ok: true, tickets: [], counts: {} };
  });
  const apiBlob = vi.fn<ApiClient["apiBlob"]>().mockResolvedValue(new Blob(["image"]));
  const store = createSupportStore({
    api: api as unknown as ApiClient["api"],
    apiBlob,
    t: (key: string) => key,
    showToast: vi.fn(),
  });
  store.openedTicketId = 7;
  store.openedTicket = { ticket_id: 7, status: "open" };
  return { api, apiBlob, store };
}

function makeListStore(responses: unknown[]) {
  const api = vi.fn(async () => responses.shift() ?? { ok: true, tickets: [], counts: {} });
  const store = createSupportStore({
    api: api as unknown as ApiClient["api"],
    apiBlob: vi.fn() as unknown as ApiClient["apiBlob"],
    t: (key: string) => key,
    showToast: vi.fn(),
  });
  return { api, store };
}

describe("supportStore", () => {
  it("handles maintenance in a list request without replacing tickets and permits recovery", async () => {
    const { api, store } = makeListStore([]);
    store.tickets = [{ ticket_id: 9, subject: "Existing ticket" }];
    store.loadedFilter = "active";
    api.mockRejectedValueOnce(maintenanceFailure());

    await expect(store.loadList({ force: true, showLoading: true })).resolves.toEqual({
      ok: false,
      error: "maintenance_mode",
    });

    expect(store.tickets).toEqual([{ ticket_id: 9, subject: "Existing ticket" }]);
    expect(store.loadedFilter).toBe("active");
    expect(store.loading).toBe(false);

    await store.loadList();
    expect(api).toHaveBeenCalledTimes(2);
    expect(store.tickets).toEqual([]);
  });

  it("continues rejecting ordinary service failures when loading tickets", async () => {
    const { api, store } = makeListStore([]);
    const unavailable = Object.assign(new Error("service_unavailable"), {
      status: 503,
      payload: { ok: false, error: "upstream_unavailable" },
    });
    api.mockRejectedValueOnce(unavailable);

    await expect(store.loadList()).rejects.toBe(unavailable);
    expect(store.loading).toBe(false);
  });

  it("handles maintenance while opening a ticket and preserves the held conversation", async () => {
    const { api, store } = makeSupportStore();
    store.messages = [{ message_id: 11, body: "Existing message" }];
    api.mockRejectedValueOnce(maintenanceFailure());

    await expect(store.openTicket(7, { skipPush: true })).resolves.toBeUndefined();

    expect(store.openedTicket).toEqual({ ticket_id: 7, status: "open" });
    expect(store.messages).toEqual([{ message_id: 11, body: "Existing message" }]);
    expect(store.detailLoading).toBe(false);
    expect(api).toHaveBeenCalledOnce();
  });

  it("shows a retryable load failure instead of rejecting when a ticket fails to open", async () => {
    const { api, store } = makeSupportStore();
    api.mockRejectedValueOnce(new Error("connection_failed"));

    await expect(store.openTicket(7, { skipPush: true })).resolves.toBeUndefined();
    expect(store.detailLoading).toBe(false);
    expect(store.detailLoadFailed).toBe(true);
    expect(store.openedTicket).toEqual({ ticket_id: 7, status: "open" });
  });

  it("tells a network blip apart from a missing ticket and recovers on retry", async () => {
    const replies: Array<() => Promise<unknown>> = [
      () => Promise.reject(new TypeError("Failed to fetch")),
      () => Promise.resolve({ ok: true, ticket: { ticket_id: 8, status: "open" }, messages: [] }),
      () => Promise.resolve({ ok: false, error: "not_found", message: "Ticket not found" }),
    ];
    const api = vi.fn(async (path: string) =>
      path.startsWith("/support/tickets/") && !path.endsWith("/read")
        ? (replies.shift() ?? (() => Promise.resolve({ ok: true })))()
        : { ok: true, unread: 0 }
    );
    const showToast = vi.fn();
    const store = createSupportStore({
      api: api as unknown as ApiClient["api"],
      apiBlob: vi.fn() as unknown as ApiClient["apiBlob"],
      t: (key: string) => key,
      showToast,
    });

    await store.openTicket(8, { skipPush: true });
    expect(store.openedTicket).toBeNull();
    expect(store.detailLoadFailed).toBe(true);
    expect(showToast).not.toHaveBeenCalledWith("wa_support_not_found");

    await store.openTicket(8, { skipPush: true });
    expect(store.detailLoadFailed).toBe(false);
    expect(store.openedTicket).toEqual({ ticket_id: 8, status: "open" });

    store.closeTicketView({ skipPush: true });
    await store.openTicket(9, { skipPush: true });
    expect(store.openedTicket).toBeNull();
    expect(store.detailLoadFailed).toBe(false);
    expect(showToast).toHaveBeenCalledWith("wa_support_not_found");
    store.closePolling();
  });

  it("handles maintenance in background unread hydration without replacing the held count", async () => {
    const { api, store } = makeSupportStore();
    store.hydrateUnread(4);
    api.mockRejectedValueOnce(maintenanceFailure());

    await expect(store.refreshUnread()).resolves.toEqual({
      ok: false,
      error: "maintenance_mode",
    });

    expect(store.unreadCount).toBe(4);
    expect(store.unreadLoading).toBe(false);
    await store.refreshUnread();
    expect(api).toHaveBeenCalledTimes(2);
    expect(store.unreadCount).toBe(0);
  });

  it("keeps unexpected unread failures visible to callers", async () => {
    const { api, store } = makeSupportStore();
    const failure = new Error("connection_failed");
    api.mockRejectedValueOnce(failure);

    await expect(store.refreshUnread()).rejects.toBe(failure);
    expect(store.unreadLoading).toBe(false);
  });

  it("loads exact custom emoji IDs through the authenticated ticket-scoped API", async () => {
    const { apiBlob, store } = makeSupportStore();
    const signal = new AbortController().signal;
    const id = "5368324170671202286";
    await store.loadCustomEmojiMedia(7, id, signal);
    expect(apiBlob).toHaveBeenCalledExactlyOnceWith(`/support/tickets/7/emoji/${id}`, { signal });
  });

  it.each([
    ["../7", "5368324170671202286"],
    ["0", "5368324170671202286"],
    ["7", "0"],
    ["7", "5368324170671202286/../../secret"],
  ])(
    "rejects unsafe ticket/emoji identifiers before requesting media: %s / %s",
    async (ticket, id) => {
      const { apiBlob, store } = makeSupportStore();
      await expect(
        store.loadCustomEmojiMedia(ticket, id, new AbortController().signal)
      ).rejects.toThrow("invalid_custom_emoji");
      expect(apiBlob).not.toHaveBeenCalled();
    }
  );

  it("ignores concurrent replies while the first request is in flight", async () => {
    const { api, store } = makeSupportStore();

    const results = await Promise.all([
      store.sendReply("Please help"),
      store.sendReply("Please help"),
    ]);

    const replyCalls = api.mock.calls.filter(
      ([path, options]) =>
        path === "/support/tickets/7/messages" &&
        (options as RequestInit | undefined)?.method === "POST"
    );
    expect(replyCalls).toHaveLength(1);
    expect(results).toEqual([true, false]);
    expect(store.messages).toHaveLength(1);
  });

  it("translates a reply rate limit that arrives as a 429", async () => {
    const api = vi.fn();
    const showToast = vi.fn();
    const store = createSupportStore({
      api: api as unknown as ApiClient["api"],
      apiBlob: vi.fn() as unknown as ApiClient["apiBlob"],
      t: (key: string) => key,
      showToast,
    });
    store.openedTicketId = 7;
    api.mockRejectedValueOnce(
      Object.assign(new Error("service_unavailable"), {
        status: 429,
        payload: { ok: false, error: "support_message_rate_limited", message: "limit" },
      })
    );
    api.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(store.sendReply("Please help")).resolves.toBe(false);
    await expect(store.sendReply("Please help")).resolves.toBe(false);

    expect(showToast).toHaveBeenNthCalledWith(1, "wa_support_message_rate_limited");
    expect(showToast).toHaveBeenNthCalledWith(2, "wa_support_send_failed");
  });

  it("signals typing without posting a ticket message", async () => {
    const { api, store } = makeSupportStore();

    store.notifyTyping(true);
    await vi.waitFor(() =>
      expect(api).toHaveBeenCalledWith("/support/tickets/7/typing", {
        method: "POST",
        body: JSON.stringify({ typing: true }),
      })
    );
    store.notifyTyping(false);
    await vi.waitFor(() =>
      expect(api).toHaveBeenCalledWith("/support/tickets/7/typing", {
        method: "POST",
        body: JSON.stringify({ typing: false }),
      })
    );

    expect(api.mock.calls.filter(([path]) => path === "/support/tickets/7/messages")).toHaveLength(
      0
    );
  });

  it("tracks which filter the held ticket list belongs to", async () => {
    const { store } = makeListStore([
      { ok: true, tickets: [{ ticket_id: 1 }], counts: { active: 1, total: 1 } },
      { ok: true, tickets: [], counts: { active: 1, closed: 0, total: 1 } },
    ]);

    expect(store.loadedFilter).toBe("");

    await store.loadList();
    expect(store.loadedFilter).toBe("active");

    store.setStatusFilter("closed");
    expect(store.loadedFilter).toBe("active");
    await vi.waitFor(() => expect(store.loadedFilter).toBe("closed"));
  });

  it("zeroes ticket counts the API stopped reporting", async () => {
    const { store } = makeListStore([
      { ok: true, tickets: [], counts: { active: 1, awaiting_admin: 1, total: 1 } },
      { ok: true, tickets: [], counts: { active: 1, awaiting_user: 1, total: 1 } },
    ]);

    await store.loadList();
    expect(store.counts.awaiting_admin).toBe(1);

    await store.loadList({ force: true });
    expect(store.counts).toMatchObject({ awaiting_admin: 0, awaiting_user: 1, active: 1 });
  });

  it("clears cached unread markers and refreshes unread count when marking a ticket read", async () => {
    const { api, store } = makeSupportStore();
    store.tickets = [
      { ticket_id: 7, subject: "Admin notice", unread_user_count: 1 },
      { ticket_id: 8, subject: "Other", unread_user_count: 2 },
    ];
    store.openedTicket = { ticket_id: 7, status: "awaiting_user", unread_user_count: 1 };
    store.unreadCount = 3;
    api.mockImplementation(async (path: string) => {
      if (path === "/support/tickets/7/read") return { ok: true };
      if (path === "/support/unread") return { ok: true, unread: 2 };
      return { ok: true };
    });

    await store.markRead(7);

    expect(store.openedTicket?.unread_user_count).toBe(0);
    expect(store.tickets[0]?.unread_user_count).toBe(0);
    expect(store.tickets[1]?.unread_user_count).toBe(2);
    expect(store.unreadCount).toBe(2);
  });
});
