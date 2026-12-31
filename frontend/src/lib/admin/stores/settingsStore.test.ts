import { describe, expect, it, vi } from "vitest";
import { QueryClient } from "@tanstack/svelte-query";

import { createSettingsStore } from "./settingsStore.svelte.js";

describe("settingsStore", () => {
  it.each([
    { ok: false, error: "rate_limited", retry_after: 12 },
    Object.assign(new Error("service_unavailable"), {
      status: 429,
      payload: { ok: false, error: "rate_limited", retry_after: 12 },
    }),
  ])("can retry a rate-limited settings read and retains existing edits", async (failure) => {
    const sections = [{ id: "general", fields: [{ key: "EXAMPLE", value: "old" }] }];
    const api = vi.fn().mockResolvedValueOnce({ ok: true, sections });
    if (failure instanceof Error) api.mockRejectedValueOnce(failure);
    else api.mockResolvedValueOnce(failure);
    api.mockResolvedValueOnce({ ok: true, sections });
    const client = new QueryClient();
    const store = createSettingsStore({
      api: api as never,
      queryClient: client,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    await store.loadSettings();
    store.markDirty("EXAMPLE", "new");
    const start = Date.now();
    await store.loadSettings({ refresh: true });
    expect(store.settingsLoadError).toContain("Too many requests");
    expect(store.settingsRetryAt).toBeGreaterThanOrEqual(start + 12000);
    expect(store.settingsSections).toEqual(sections);
    expect(store.settingsDirty.EXAMPLE.value).toBe("new");
    await store.loadSettings({ refresh: true });
    expect(store.settingsLoadError).toBe("");
    expect(store.settingsRetryAt).toBeNull();
    expect(store.settingsDirty.EXAMPLE.value).toBe("new");
    client.clear();
  });
  it("refreshes required channel diagnostics after changing the saved channel", async () => {
    const firstCheck = {
      channel_id: -100123,
      status: "available",
      checked_at: "2026-10-24T10:00:00Z",
    };
    const nextCheck = {
      channel_id: -100456,
      status: "missing_rights",
      checked_at: "2026-10-24T10:01:00Z",
    };
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, sections: [], required_channel_diagnostics: firstCheck })
      .mockResolvedValueOnce({ ok: true, applied: 1, not_applied: [], reverted: 0 })
      .mockResolvedValueOnce({ ok: true, sections: [], required_channel_diagnostics: nextCheck });
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    await store.loadSettings();
    expect(store.requiredChannelDiagnostics).toEqual(firstCheck);
    store.markDirty("REQUIRED_CHANNEL_ID", -100456);

    await expect(
      store.saveSettings(() => {
        expect(store.requiredChannelDiagnostics).toBeNull();
      })
    ).resolves.toBe(true);

    expect(store.requiredChannelDiagnostics).toEqual(nextCheck);
  });

  it("clears diagnostics when an optional response field is absent", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        sections: [],
        required_channel_diagnostics: {
          channel_id: -100123,
          status: "available",
          checked_at: "2026-10-24T10:00:00Z",
        },
      })
      .mockResolvedValueOnce({ ok: true, sections: [] });
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    await store.loadSettings();
    await store.loadSettings({ refresh: true });
    expect(store.requiredChannelDiagnostics).toBeNull();
  });

  it("explains rejected payment origins and preserves the unsaved value", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, sections: [] })
      .mockResolvedValueOnce({
        ok: false,
        errors: { PAYKILLA_BASE_URL: "unapproved_payment_api_origin" },
      });
    const onToast = vi.fn();
    const store = createSettingsStore({
      api: api as never,
      at: (key, params, fallback) => {
        if (key === "error_payment_api_origin") return "Configure the API origin in .env";
        if (key === "settings_validation_errors") return String(params?.errors);
        return fallback || "";
      },
      onToast,
    });
    await store.loadSettings();
    store.markDirty("PAYKILLA_BASE_URL", "https://unapproved.example");

    await expect(store.saveSettings()).resolves.toBe(false);

    expect(onToast).toHaveBeenCalledWith("PAYKILLA_BASE_URL: Configure the API origin in .env");
    expect(store.settingsDirty.PAYKILLA_BASE_URL.value).toBe("https://unapproved.example");
    expect(store.settingsSaving).toBe(false);
  });

  it("reuses the settings query and refreshes it explicitly", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      sections: [],
      features: [],
      partner_encryption_available: false,
    });
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
      queryClient,
    });

    await store.loadSettings();
    await store.loadSettings();
    expect(api).toHaveBeenCalledTimes(1);

    await store.loadSettings({ refresh: true });
    expect(api).toHaveBeenCalledTimes(2);
    queryClient.clear();
  });

  it("keeps the saved value visible, then reports successful persistence", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        sections: [
          {
            id: "general",
            fields: [
              {
                key: "WEBAPP_TITLE",
                label: "Title",
                overridden: false,
                value: "Old title",
              },
            ],
          },
        ],
      })
      .mockResolvedValueOnce({ ok: true, applied: 1, not_applied: [], reverted: 0 })
      .mockResolvedValueOnce({
        ok: true,
        sections: [
          {
            id: "general",
            fields: [
              {
                key: "WEBAPP_TITLE",
                label: "Title",
                overridden: true,
                value: "New title",
              },
            ],
          },
        ],
      });
    const onToast = vi.fn();
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast,
    });

    await store.loadSettings();
    store.markDirty("WEBAPP_TITLE", "New title");
    const onSettingsSaved = vi.fn(() => {
      expect(store.settingsSections[0].fields[0].value).toBe("New title");
      expect(store.settingsSections[0].fields[0].overridden).toBe(true);
    });

    await expect(store.saveSettings(onSettingsSaved)).resolves.toBe(true);

    expect(onSettingsSaved).toHaveBeenCalledOnce();
    expect(onToast).toHaveBeenCalledWith("Settings saved");
    expect(store.settingsSections[0].fields[0].value).toBe("New title");
  });

  it("drops every change at once, the drafts of separate editors too", () => {
    const api = vi.fn();
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    const discard = vi.fn();
    const left = vi.fn();
    store.registerExtraSaver(vi.fn(), discard);
    store.registerExtraSaver(vi.fn());
    store.registerExtraSaver(vi.fn(), left)();
    store.markDirty("WEBAPP_TITLE", "New title");
    store.markDirty("DEFAULT_LANGUAGE", "en");

    store.discardChanges();

    expect(store.settingsDirty).toEqual({});
    expect(discard).toHaveBeenCalledOnce();
    expect(left).not.toHaveBeenCalled();
    expect(api).not.toHaveBeenCalled();
  });

  it("saves only the named settings and keeps the rest pending", async () => {
    const api = vi.fn(async (_path: string, _options?: RequestInit) => ({
      ok: true,
      sections: [],
    }));
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    const extraSaver = vi.fn();
    store.registerExtraSaver(extraSaver);
    store.markDirty("WEBAPP_TITLE", "New title");
    store.markDirty("PAYMENT_METHODS_DISPLAY_MODE", "buttons");

    const only = ["PAYMENT_METHODS_DISPLAY_MODE"];
    await expect(store.saveSettings(undefined, { only })).resolves.toBe(true);

    expect(JSON.parse(String(api.mock.calls[0][1]?.body))).toEqual({
      updates: { PAYMENT_METHODS_DISPLAY_MODE: "buttons" },
      deletes: [],
    });
    expect(extraSaver).not.toHaveBeenCalled();
    expect(store.settingsDirty).toEqual({ WEBAPP_TITLE: { value: "New title", deleted: false } });
    // Nothing of these is pending any more: no request.
    const requests = api.mock.calls.length;
    await expect(store.saveSettings(undefined, { only })).resolves.toBe(true);
    expect(api.mock.calls).toHaveLength(requests);
  });

  it("keeps what was typed while the request ran", async () => {
    let answer: (value: unknown) => void = () => {};
    const api = vi.fn((_path: string, options?: RequestInit) =>
      options?.method === "PATCH"
        ? new Promise((resolve) => (answer = resolve))
        : Promise.resolve({ ok: true, sections: [] })
    );
    const store = createSettingsStore({
      api: api as never,
      at: (_key, _params, fallback) => fallback || "",
      onToast: vi.fn(),
    });
    store.markDirty("WEBAPP_TITLE", "One");
    store.markDirty("PAYMENT_METHODS_DISPLAY_MODE", "buttons");
    const saving = store.saveSettings();
    store.markDirty("WEBAPP_TITLE", "One and more");
    answer({ ok: true });
    await expect(saving).resolves.toBe(true);
    expect(store.settingsDirty).toEqual({
      WEBAPP_TITLE: { value: "One and more", deleted: false },
    });
  });
});
