import { afterEach, describe, expect, it, vi } from "vitest";

import { buttonsForPayload, createBroadcastStore } from "./broadcastStore.svelte";
import { activeEmailSubject, draftTitle, emailSubjectUpdate } from "./broadcastEditor";
import { historyItemFromWire } from "./broadcastHistory";
import { broadcastPlatformLabel } from "../broadcastPlatformLabel";

describe("draftTitle", () => {
  const draft = { broadcastId: 7, texts: { ru: "<b>Привет</b> &amp; {first_name}" } };

  it("uses the visible Telegram text and keeps placeholders", () => {
    expect(draftTitle({ ...draft, emailSubjects: {} })).toBe("#7 · Привет & {first_name}");
  });

  it("keeps a plain subject literal and does not split a Unicode character", () => {
    const text = "<b>" + "x".repeat(56) + "🙂";
    expect(draftTitle({ ...draft, emailSubjects: { ru: text + "!" } })).toBe("#7 · " + text);
  });
});

function makeSessionStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => {
      values.set(key, value);
    }),
  };
}

function makeStore(api = vi.fn()) {
  return createBroadcastStore({
    api,
    onToast: vi.fn(),
    at: (_key: string, _params?: Record<string, unknown>, fallback?: string) => fallback || _key,
  });
}

describe("broadcastStore", () => {
  it("reuses translations, audiences and buttons without rescheduling the original", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      broadcast: {
        broadcast_id: 56,
        status: "draft",
        updated_at: "2030-01-03T03:00:00Z",
      },
    });
    const store = makeStore(api);
    const item = historyItemFromWire({
      broadcast_id: 55,
      status: "completed",
      targets: ["active", "expired"],
      channels: ["telegram", "notify:push"],
      texts: { en: "Hello", ru: "Привет" },
      email_subjects: { en: "News" },
      scheduled_at: "2020-01-01T10:00:00Z",
      buttons: [
        { kind: "webapp_section", section: "gift-new", labels: { en: "Gift" } },
        { kind: "url", url: "https://example.com", icon_emoji: "🚀" },
      ],
    })!;
    store.openMessage(item, null);
    expect(store.broadcastScheduleEnabled).toBe(false);
    expect(store.broadcastDraftId).toBeNull();
    expect(store.broadcastTarget).toBe("active,expired");
    expect(store.broadcastButtons[0].id).not.toEqual(store.broadcastButtons[1].id);
    await store.saveDraft();
    expect(JSON.parse(api.mock.calls[0][1].body)).toMatchObject({
      save_as_draft: true,
      draft_id: null,
      scheduled_at: null,
      channels: item.channels,
      texts: item.texts,
      email_subjects: { en: "News" },
      targets: item.targets,
      buttons: [
        { section: "gift-new", labels: { en: "Gift" } },
        { url: "https://example.com", icon_emoji: "🚀" },
      ],
    });
    expect(store.broadcastDraftId).toBe(56);
    expect(store.broadcastHistory).toEqual([]);
    expect(store.broadcastTexts).toEqual(item.texts);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("labels platform keys retained by history and exclusions after discovery changes", () => {
    const at = (_key: string, vars?: Record<string, unknown>, fallback = "") =>
      fallback.replace("{id}", String(vars?.id));
    expect(broadcastPlatformLabel("platform:ios", at)).toBe("iOS");
    expect(broadcastPlatformLabel("platform:openwrt", at)).toBe("openwrt");
    expect(broadcastPlatformLabel("platform:id-abcd1234abcd1234abcd1234", at)).toBe(
      "Device platform · abcd1234"
    );
    expect(broadcastPlatformLabel("tariff:ios", at)).toBeNull();
  });

  it.each(["render", "send_telegram", "send", "schedule", "single-user"] as const)(
    "preserves ordinary/custom button icons and plain captions through %s",
    async (mode) => {
      const api = vi.fn().mockResolvedValue({
        ok: true,
        queued: 1,
        failed: 0,
        rendered_text: "Hello",
        unknown_shortcodes: [],
      });
      const store = makeStore(api);
      store.updateField({
        broadcastText: "Hello",
        broadcastTelegramEnabled: true,
        broadcastEmailEnabled: true,
        broadcastEmailSubject: "News",
        broadcastScheduleEnabled: mode === "schedule",
        broadcastScheduledAt: "2035-05-20T12:00",
      });
      store.addButton();
      store.updateButton(0, {
        label: "Open",
        url: "https://example.com",
        iconCustomEmojiId: null,
        iconEmoji: "🚀",
      });
      store.addButton();
      store.updateButton(1, {
        kind: "webapp_section",
        section: "install",
        platform: "ios",
        app: "client-v2",
        label: "Account",
        iconCustomEmojiId: "5368324170671202286",
        iconEmoji: "👩🏽‍💻",
      });
      if (mode === "render" || mode === "send_telegram") await store.sendPreview(mode);
      else if (mode === "single-user") {
        await store.sendToUser({
          userId: 42,
          text: "Hello",
          channels: ["telegram", "email"],
          emailSubject: "News",
          buttons: store.broadcastButtons,
        });
      } else await store.runBroadcast();
      const request = api.mock.calls.find(([, options]) => options?.method === "POST");
      expect(request).toBeDefined();
      const payload = JSON.parse(request![1].body);
      expect(payload.buttons).toEqual([
        expect.objectContaining({
          label: "Open",
          icon_custom_emoji_id: null,
          icon_emoji: "🚀",
        }),
        expect.objectContaining({
          label: "Account",
          platform: "ios",
          app: "client-v2",
          icon_custom_emoji_id: "5368324170671202286",
          icon_emoji: "👩🏽‍💻",
        }),
      ]);
      if (mode !== "render" && mode !== "send_telegram")
        expect(payload.channels).toEqual(["telegram", "email"]);
      if (mode === "schedule") expect(payload.scheduled_at).toBeTruthy();
    }
  );

  it("keeps icon metadata on reordered support buttons and clears both icon fields", () => {
    const store = makeStore();
    store.addButton();
    store.updateButton(0, {
      url: "https://example.com",
      iconCustomEmojiId: "5368324170671202286",
      iconEmoji: "🔥",
    });
    store.addButton();
    store.moveButton(0, 1);
    expect(buttonsForPayload(store.broadcastButtons)[1]).toMatchObject({
      icon_custom_emoji_id: "5368324170671202286",
      icon_emoji: "🔥",
    });
    store.updateButton(1, { iconCustomEmojiId: null, iconEmoji: "" });
    expect(buttonsForPayload(store.broadcastButtons)[1]).toMatchObject({
      icon_custom_emoji_id: null,
      icon_emoji: "",
    });
  });

  it("preserves exact history icon IDs for replay and never converts numeric IDs", () => {
    const history = historyItemFromWire({
      broadcast_id: 12,
      buttons: [
        {
          kind: "url",
          label: "Open",
          url: "https://example.com",
          icon_custom_emoji_id: "5368324170671202286",
          icon_emoji: "🔥",
        },
        { icon_custom_emoji_id: 5368324170671202000 },
      ],
    });
    expect(history?.buttons[0]).toMatchObject({
      iconCustomEmojiId: "5368324170671202286",
      iconEmoji: "🔥",
    });
    expect(history?.buttons[1].iconCustomEmojiId).toBeNull();
    const replayed = history!.buttons.map((button, index) => ({
      ...button,
      id: index,
      kind: "url" as const,
    }));
    expect(buttonsForPayload(replayed)[0]).toMatchObject({
      icon_custom_emoji_id: "5368324170671202286",
      icon_emoji: "🔥",
    });
  });

  it("refreshes old cached counts that do not carry email availability", async () => {
    const storage = makeSessionStorage({
      "remnawave-admin:broadcast-audience-counts": JSON.stringify({
        counts: { all: 1 },
        loadedAt: Date.now(),
      }),
    });
    vi.stubGlobal("window", { sessionStorage: storage });
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { all: 2 },
      email_enabled: true,
    });
    const store = makeStore(api);

    expect(store.broadcastEmailAvailabilityKnown).toBe(false);

    await store.loadCounts();

    expect(api).toHaveBeenCalledWith("/admin/broadcast/audience-counts");
    expect(store.broadcastCounts?.all).toBe(2);
    expect(store.broadcastEmailAvailable).toBe(true);
    expect(store.broadcastEmailAvailabilityKnown).toBe(true);
  });

  it("allows email channel before the availability check completes", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      queued: 0,
      failed: 0,
      email_queued: 1,
      channels: ["email"],
    });
    const store = makeStore(api);
    store.updateField({
      broadcastTelegramEnabled: false,
      broadcastEmailEnabled: true,
      broadcastText: "Hello",
    });

    expect(store.canSubmit()).toBe(true);

    await store.runBroadcast();

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(payload.channels).toEqual(["email"]);
    expect(payload.exclude_blocked_telegram).toBeNull();
  });

  it("preserves a negative internal user id for an email-only message", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true });
    const store = makeStore(api);

    expect(
      await store.sendToUser({
        userId: -1351969585506524,
        text: "Hello",
        channels: ["email"],
        emailSubject: "News",
        buttons: [],
        surveyId: 7,
      })
    ).toBeNull();

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(payload.target).toBe("user:-1351969585506524");
    expect(payload.survey_id).toBe(7);
    expect(payload.channels).toEqual(["email"]);
    expect(payload.scheduled_at).toBeNull();
  });

  it("schedules a personal message for one user at the selected local time", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true });
    const store = makeStore(api);
    const scheduledAt = "2099-05-20T14:30";

    expect(
      await store.sendToUser({
        userId: 42,
        text: "Hello",
        channels: ["telegram", "email"],
        emailSubject: "News",
        buttons: [],
        scheduledAt,
      })
    ).toBeNull();

    expect(api).toHaveBeenCalledTimes(1);
    expect(api.mock.calls[0][0]).toBe("/admin/broadcast");
    expect(api.mock.calls[0][1].method).toBe("POST");
    expect(JSON.parse(api.mock.calls[0][1].body)).toMatchObject({
      target: "user:42",
      channels: ["telegram", "email"],
      scheduled_at: new Date(scheduledAt).toISOString(),
    });
  });

  it.each(["", "invalid", "2000-01-01T00:00"])(
    "rejects an invalid personal message schedule (%j) before sending",
    async (scheduledAt) => {
      const api = vi.fn();
      const store = makeStore(api);

      expect(
        await store.sendToUser({
          userId: 42,
          text: "Hello",
          channels: ["telegram"],
          emailSubject: "",
          buttons: [],
          scheduledAt,
        })
      ).toBe("The send time must be in the future");
      expect(api).not.toHaveBeenCalled();
    }
  );

  it("keeps a plugin-only selection through preview, sending and cached discovery", async () => {
    vi.stubGlobal("window", { sessionStorage: makeSessionStorage() });
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { all: 2 },
      email_enabled: false,
      audiences: [],
      plugin_channels: [{ key: "example:push", label: "Push" }],
    });
    const store = makeStore(api);
    await store.loadCounts();
    expect(makeStore(api).broadcastPlugins).toEqual([{ key: "example:push", label: "Push" }]);
    store.updateField({ broadcastText: "Hello", broadcastTelegramEnabled: false });
    expect(store.canSubmit()).toBe(false);
    store.updateField({ broadcastSelectedPlugins: ["example:push"] });
    expect(store.canSubmit()).toBe(true);
    await store.sendPreview("render");
    await store.runBroadcast();
    for (const index of [1, 2]) {
      expect(JSON.parse(api.mock.calls[index][1].body).channels).toEqual(["example:push"]);
    }
  });

  it("uses the server-side blocked-recipient default for broadcasts", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      queued: 1,
      failed: 0,
      email_queued: 0,
      channels: ["telegram"],
    });
    const store = makeStore(api);
    store.updateField({ broadcastText: "Hello" });

    await store.runBroadcast();

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(payload.exclude_blocked_telegram).toBeNull();
  });

  it("adds server-discovered audience options with localized labels", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { all: 2, "segment:priority": 1 },
      audiences: [
        {
          target: "segment:priority",
          label_key: "broadcast_target_priority",
          fallback_label: "Priority users",
          order: 10,
        },
      ],
      email_enabled: false,
    });
    const store = makeStore(api);

    await store.loadCounts();

    expect(store.BROADCAST_TARGET_OPTIONS).toContainEqual({
      value: "segment:priority",
      label: "Priority users",
    });
    expect(store.broadcastCounts?.["segment:priority"]).toBe(1);
  });

  it("keeps unavailable extension audiences visible as locked grouped options", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { all: 2 },
      audiences: [
        {
          target: "segment:licensed",
          label_key: "broadcast_target_licensed",
          fallback_label: "Licensed audience",
          group_label_key: "broadcast_audience_group_extensions",
          group_fallback_label: "Extensions",
          available: false,
          order: 10,
        },
      ],
      email_enabled: false,
    });
    const store = makeStore(api);

    await store.loadCounts();

    expect(store.BROADCAST_TARGET_OPTIONS).toContainEqual({
      value: "segment:licensed",
      label: "Licensed audience",
      group: "Extensions",
      disabled: true,
      locked: true,
    });
  });

  it("restores platform options and unknown counts from the fresh audience catalog", async () => {
    vi.stubGlobal("window", { sessionStorage: makeSessionStorage() });
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { "platform:ios": null },
      audiences: [
        {
          target: "platform:ios",
          label_key: "broadcast_target_platform_ios",
          fallback_label: "iOS",
          group_label_key: "broadcast_audience_group_platforms",
          group_fallback_label: "Registered device platform",
        },
      ],
      email_enabled: true,
    });
    await makeStore(api).loadCounts();
    const restored = makeStore(api);
    await restored.loadCounts();
    expect(api).toHaveBeenCalledTimes(1);
    expect(restored.broadcastCounts?.["platform:ios"]).toBeNull();
    expect(restored.BROADCAST_TARGET_OPTIONS).toContainEqual({
      value: "platform:ios",
      label: "iOS",
      group: "Registered device platform",
    });
  });

  it("keeps a full catalog request on dropdown open while local counts are pending", async () => {
    const storage = makeSessionStorage();
    vi.stubGlobal("window", { sessionStorage: storage });
    let finishLocal!: (result: unknown) => void;
    const api = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (finishLocal = resolve)))
      .mockResolvedValueOnce({
        ok: true,
        counts: { all: 4, "platform:ios": 2 },
        email_enabled: true,
        audiences: [{ target: "platform:ios", label_key: "ios", fallback_label: "iOS" }],
      });
    const store = makeStore(api);
    const entering = store.loadCounts({ forSelection: true });
    expect(api).toHaveBeenCalledWith("/admin/broadcast/audience-counts?scope=local");
    const opening = store.loadCounts();
    store.updateField({ broadcastTarget: "platform:ios", broadcastText: "Draft" });
    finishLocal({ ok: true, counts: { all: 4 }, email_enabled: true, audiences: [] });
    await Promise.all([entering, opening]);
    expect(api.mock.calls.map(([path]) => path)).toEqual([
      "/admin/broadcast/audience-counts?scope=local",
      "/admin/broadcast/audience-counts",
    ]);
    expect(storage.setItem).toHaveBeenCalledTimes(1);
    expect(store.broadcastTargetError).toBeNull();
    expect(store.broadcastTarget).toBe("platform:ios");
    expect(store.broadcastText).toBe("Draft");
    expect(store.broadcastCounts).toEqual({ all: 4, "platform:ios": 2 });
  });

  it.each(["active,platform:ios", "active_never_connected"])(
    "loads the full catalog for restored target %s and preserves it when discovery fails",
    async (target) => {
      const api = vi.fn().mockRejectedValue(new Error("Service unavailable"));
      const store = makeStore(api);
      store.updateField({ broadcastTarget: target });
      await store.loadCounts({ forSelection: true });
      expect(api).toHaveBeenCalledWith("/admin/broadcast/audience-counts");
      expect(store.broadcastTarget).toBe(target);
      expect(store.broadcastTargetError).toBeNull();
    }
  );

  it("reuses local counts without replacing cached platform groups or marking them fresh", async () => {
    const key = "remnawave-admin:broadcast-audience-counts";
    const storage = makeSessionStorage({
      [key]: JSON.stringify({
        loadedAt: Date.now() - 60_000,
        counts: { all: 2, active_never_connected: 1, "platform:ios": 2 },
        emailAvailable: false,
        audiences: [{ target: "platform:ios", labelKey: "ios", fallbackLabel: "iOS" }],
      }),
    });
    vi.stubGlobal("window", { sessionStorage: storage });
    const api = vi.fn().mockResolvedValue({
      ok: true,
      counts: { all: 3, active_never_connected: null },
      email_enabled: true,
      audiences: [],
    });
    const store = makeStore(api);
    await store.loadCounts({ forSelection: true });
    await store.loadCounts({ forSelection: true });
    expect(api).toHaveBeenCalledTimes(1);
    expect(store.broadcastCounts).toEqual({ all: 3, active_never_connected: 1, "platform:ios": 2 });
    expect(store.BROADCAST_TARGET_OPTIONS).toContainEqual({ value: "platform:ios", label: "iOS" });
    expect(storage.setItem).not.toHaveBeenCalled();
    await store.loadCounts();
    expect(api).toHaveBeenLastCalledWith("/admin/broadcast/audience-counts");
  });

  it("sends broadcast buttons with Telegram preview requests", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      rendered_text: "Hello",
      rendered_subject: null,
      unknown_shortcodes: [],
      length: 5,
      sent: true,
    });
    const store = makeStore(api);
    store.updateField({ broadcastText: "Hello" });
    store.addButton();
    store.updateButton(0, { label: "Open", url: "https://example.com" });

    await store.sendPreview("send_telegram");

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(api.mock.calls[0][0]).toBe("/admin/broadcast/preview");
    expect(payload.buttons).toEqual([
      {
        kind: "url",
        label: "Open",
        labels: {},
        url: "https://example.com",
        promo_code: "",
        section: "",
        icon_custom_emoji_id: null,
        icon_emoji: "",
      },
    ]);
  });

  it("normalizes Telegram shortcuts in ordinary link buttons", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      rendered_text: "Hello",
      rendered_subject: null,
      unknown_shortcodes: [],
      length: 5,
      sent: true,
    });
    const store = makeStore(api);
    store.updateField({ broadcastText: "Hello" });
    store.addButton();
    store.updateButton(0, { label: "Support", url: "@help_center" });

    await store.sendPreview("send_telegram");

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(payload.buttons[0].url).toBe("https://t.me/help_center");
  });

  it("uses the first localized draft when previewing before a language is selected", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      rendered_text: "Привет",
      rendered_subject: null,
      unknown_shortcodes: [],
      length: 6,
      sent: true,
    });
    const store = makeStore(api);
    store.updateField({ broadcastTexts: { ru: "Привет" } });

    await store.sendPreview("send_telegram");

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(payload.text).toBe("Привет");
  });

  it("keeps codes owned by a customer in their own dropdown group, below the shared ones", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      promos: [
        { code: "SOLO", is_active: true, max_activations: 1, current_activations: 0, user_id: 42 },
        { code: "SALE10", is_active: true, max_activations: 100, current_activations: 5 },
        // One allowed activation without an owner is an ordinary shared code.
        { code: "ONCE", is_active: true, max_activations: 1, current_activations: 0 },
      ],
    });
    const store = makeStore(api);

    await store.loadPromoOptions();

    expect(store.broadcastPromoOptions).toEqual([
      { value: "SALE10", label: "SALE10 · 5/100", group: "Shared codes" },
      { value: "ONCE", label: "ONCE · 0/1", group: "Shared codes" },
      { value: "SOLO", label: "SOLO · 0/1", group: "Personal codes" },
    ]);
    expect(api).toHaveBeenCalledWith("/admin/promos/options");
  });

  it("keeps shared suggestions before personal suggestions while searching", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      promos: [
        { code: "PERSONAL", max_activations: 1, current_activations: 0, user_id: 42 },
        { code: "PERSONAL-SHARED", max_activations: 20, current_activations: 0, user_id: null },
      ],
    });
    const store = makeStore(api);

    await store.loadPromoOptions("personal");

    expect(api).toHaveBeenCalledWith("/admin/promos/options?query=personal");
    expect(store.broadcastPromoOptions.map((option) => option.value)).toEqual([
      "PERSONAL-SHARED",
      "PERSONAL",
    ]);
  });

  it("ignores suggestions from an older search that finishes last", async () => {
    let resolveOld: (value: unknown) => void = () => {};
    let resolveNew: (value: unknown) => void = () => {};
    const api = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveOld = resolve;
          })
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveNew = resolve;
          })
      );
    const store = makeStore(api);

    const oldSearch = store.loadPromoOptions("old");
    const newSearch = store.loadPromoOptions("new");
    resolveNew({
      ok: true,
      promos: [{ code: "NEW", max_activations: 10, current_activations: 0, user_id: null }],
    });
    await newSearch;
    resolveOld({
      ok: true,
      promos: [{ code: "OLD", max_activations: 10, current_activations: 0, user_id: null }],
    });
    await oldSearch;

    expect(store.broadcastPromoOptions.map((option) => option.value)).toEqual(["NEW"]);
  });

  it("keeps manual promo entry available when suggestions fail", async () => {
    const api = vi.fn().mockResolvedValue({ ok: false, error: "unavailable" });
    const store = makeStore(api);

    await store.loadPromoOptions("manual");

    expect(store.broadcastPromoOptions).toEqual([]);
    expect(store.broadcastPromoOptionsLoaded).toBe(true);
    expect(store.broadcastPromoOptionsLoading).toBe(false);
  });

  it("sends a future ISO timestamp for a scheduled broadcast", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      queued: 0,
      failed: 0,
      email_queued: 0,
      channels: ["telegram"],
      broadcast: {
        broadcast_id: 7,
        status: "scheduled",
        target: "all",
        channels: ["telegram"],
        texts: { ru: "Позже" },
        email_subjects: {},
        buttons: [],
        scheduled_at: "2031-05-20T11:30:00.000Z",
        created_at: "2031-05-20T10:00:00.000Z",
        updated_at: "2031-05-20T10:00:00.000Z",
      },
    });
    const store = makeStore(api);
    store.updateField({
      broadcastText: "Later",
      broadcastScheduleEnabled: true,
      broadcastScheduledAt: "2031-05-20T14:30",
    });

    await store.runBroadcast();

    const payload = JSON.parse(api.mock.calls[0][1].body);
    expect(new Date(payload.scheduled_at).getTime()).toBe(new Date("2031-05-20T14:30").getTime());
    expect(store.broadcastHistory[0]?.status).toBe("scheduled");
    expect(store.broadcastScheduleEnabled).toBe(false);
  });

  it("shows a queued broadcast in history as soon as creation succeeds", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      queued: 0,
      failed: 0,
      email_queued: 0,
      channels: ["telegram"],
      broadcast: {
        broadcast_id: 8,
        status: "queued",
        target: "all",
        channels: ["telegram"],
        texts: { en: "Hello" },
      },
    });
    const onToast = vi.fn();
    const store = createBroadcastStore({
      api,
      onToast,
      at: (_key: string, _params?: Record<string, unknown>, fallback?: string) => fallback || _key,
    });
    store.updateField({ broadcastText: "Hello" });

    await store.runBroadcast();

    expect(store.broadcastHistory).toMatchObject([{ broadcastId: 8, status: "queued" }]);
    expect(store.broadcastText).toBe("");
    expect(onToast).toHaveBeenCalledWith("Broadcast queued");
  });

  it("loads, reschedules, and removes history entries", async () => {
    const item = {
      broadcast_id: 12,
      status: "scheduled",
      target: "active",
      channels: ["telegram"],
      texts: { en: "Hello" },
      email_subjects: {},
      buttons: [],
      scheduled_at: "2031-05-20T11:30:00.000Z",
      created_at: "2031-05-20T10:00:00.000Z",
      updated_at: "2031-05-20T10:00:00.000Z",
      recipient_count: 0,
      total_deliveries: 0,
      successful_deliveries: 0,
      failed_deliveries: 0,
      telegram_sent: 0,
      telegram_failed: 0,
      email_sent: 0,
      email_failed: 0,
    };
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, broadcasts: [item] })
      .mockResolvedValueOnce({
        ok: true,
        ...item,
        scheduled_at: "2031-05-21T09:00:00.000Z",
      })
      .mockResolvedValueOnce({ ok: true, deleted: true, broadcast_id: 12 });
    const store = makeStore(api);

    await store.loadHistory();
    expect(store.broadcastHistory[0]?.broadcastId).toBe(12);

    expect(await store.rescheduleBroadcast(12, "2020-01-01T00:00")).toBe(false);
    expect(api).toHaveBeenCalledTimes(1);

    expect(await store.rescheduleBroadcast(12, "2031-05-21T12:00")).toBe(true);
    expect(api.mock.calls[1][0]).toBe("/admin/broadcasts/12");
    expect(api.mock.calls[1][1].method).toBe("PATCH");

    await store.deleteBroadcast(12);
    expect(api.mock.calls[2][1].method).toBe("DELETE");
    expect(store.broadcastHistory).toEqual([]);
  });

  it("reads, edits, previews, and clears localized email subjects on reopen/repeat", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      rendered_text: "Hello",
      rendered_subject: "New subject",
      unknown_shortcodes: [],
      length: 5,
      sent: false,
      broadcast: { broadcast_id: 71, status: "queued", target: "all", channels: ["email"] },
    });
    const store = makeStore(api);
    const emailItem = (
      id: number,
      texts: Record<string, string>,
      email_subjects: Record<string, string>,
      status = "completed"
    ) =>
      historyItemFromWire({
        broadcast_id: id,
        status,
        target: "all",
        channels: ["email"],
        texts,
        email_subjects,
      })!;

    store.openMessage(
      emailItem(70, { en: "Hello", ru: "Привет" }, { en: "Old subject", ru: "Старая тема" }),
      null
    );
    expect(store.broadcastLanguage).toBe("en");
    expect(activeEmailSubject(store, "en")).toBe("Old subject");
    store.updateField(emailSubjectUpdate(store, "en", "New subject {bad}"));
    await store.sendPreview("render");
    expect(JSON.parse(api.mock.calls[0][1].body)).toMatchObject({
      email_subject: "New subject {bad}",
      email_subjects: { en: "New subject {bad}", ru: "Старая тема" },
    });
    store.updateField(emailSubjectUpdate(store, "en", ""));
    expect(store.broadcastEmailSubjects).toEqual({ ru: "Старая тема" });
    await store.runBroadcast();
    expect(JSON.parse(api.mock.calls[1][1].body)).toMatchObject({
      email_subject: "",
      email_subjects: { ru: "Старая тема" },
    });

    store.openMessage(emailItem(72, {}, { ru: "Только тема" }, "draft"), null);
    expect(store.broadcastLanguage).toBe("ru");
    expect(activeEmailSubject(store, "ru")).toBe("Только тема");
    store.updateField(emailSubjectUpdate(store, "ru", "   "));
    expect(store.broadcastEmailSubjects).toEqual({});
  });

  it("exposes single-subject bilingual and disjoint legacy email subjects on reopen", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      rendered_text: "Hello",
      rendered_subject: "Solo",
      unknown_shortcodes: [],
      length: 5,
      sent: false,
      broadcast: { broadcast_id: 81, status: "queued", target: "all", channels: ["email"] },
    });
    const store = makeStore(api);
    const emailItem = (
      id: number,
      texts: Record<string, string>,
      email_subjects: Record<string, string>
    ) =>
      historyItemFromWire({
        broadcast_id: id,
        status: "draft",
        target: "all",
        channels: ["email"],
        texts,
        email_subjects,
      })!;

    // Bilingual texts sorted en/ru with single default-language ru subject opens on ru.
    store.openMessage(emailItem(80, { en: "Hello", ru: "Привет" }, { ru: "Старая тема" }), null);
    expect(store.broadcastLanguage).toBe("ru");
    expect(activeEmailSubject(store, store.broadcastLanguage)).toBe("Старая тема");
    store.updateField(emailSubjectUpdate(store, "ru", ""));
    expect(store.broadcastEmailSubjects).toEqual({});

    // Disjoint text/subject languages expose the legacy subject without keeping an orphan ru key.
    store.openMessage(emailItem(81, { en: "Hello" }, { ru: "Old subject" }), null);
    expect(store.broadcastLanguage).toBe("en");
    expect(activeEmailSubject(store, "en")).toBe("Old subject");
    expect(store.broadcastEmailSubjects).toEqual({});
    store.updateField(emailSubjectUpdate(store, "en", "Updated"));
    await store.runBroadcast();
    expect(JSON.parse(api.mock.calls[0][1].body)).toMatchObject({
      email_subject: "",
      email_subjects: { en: "Updated" },
    });

    // Clearing a disjoint legacy subject sends empty subject/subjects.
    store.openMessage(emailItem(82, { en: "Hello" }, { ru: "Old subject" }), null);
    store.updateField(emailSubjectUpdate(store, "en", ""));
    await store.runBroadcast();
    expect(JSON.parse(api.mock.calls[1][1].body)).toMatchObject({
      email_subject: "",
      email_subjects: {},
    });

    // Fallback when no language is active.
    store.openMessage(null, null);
    store.updateField({
      broadcastText: "Hello",
      broadcastEmailEnabled: true,
      ...emailSubjectUpdate(store, "", "Solo"),
    });
    expect(activeEmailSubject(store, "")).toBe("Solo");
    await store.sendPreview("render");
    expect(JSON.parse(api.mock.calls[2][1].body)).toMatchObject({
      email_subject: "Solo",
      email_subjects: {},
    });
  });
});
