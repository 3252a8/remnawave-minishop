import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createExtensionHost,
  extensionPackageFilesMatch,
  extensionPath,
  extensionRequestPath,
} from "./extensionHost";
import { createApiClient } from "./publicApi";
import { sectionFromPath, syncSectionPath } from "./routes";

afterEach(() => vi.unstubAllGlobals());

describe("customer extension host", () => {
  it("accepts registry owner underscores while keeping signed page IDs restricted", () => {
    expect(extensionPath("a__plugin", "services")).toBe("/extensions/a__plugin/services");
    expect(() => extensionPath("sample", "bad_page")).toThrow();
    expect(extensionRequestPath("a_plugin", "/items")).toBe("/api/plugins/a_plugin/items");
  });
  it("keeps direct page links and route prefixes", () => {
    const path = extensionPath("sample", "devices", "/prefix");
    expect(path).toBe("/prefix/extensions/sample/devices");
    expect(sectionFromPath(path, "/prefix")).toBe("extensions");
    const replaceState = vi.fn();
    vi.stubGlobal("window", {
      location: { pathname: path, protocol: "https:" },
      history: { replaceState },
    });
    syncSectionPath("extensions", true, null, null, "/prefix");
    expect(window.location.pathname).toBe(path);
    expect(replaceState).not.toHaveBeenCalled();
  });

  it.each(["/../other", "/%2e%2e/admin", "/%2fadmin", "/\\admin", "https://elsewhere/path"])(
    "rejects escaping the plugin API namespace: %s",
    (path) => {
      expect(() => extensionRequestPath("sample", path)).toThrow();
    }
  );

  it("keeps ordinary path and query parameters", () => {
    expect(extensionRequestPath("sample", "/devices?cursor=1")).toBe(
      "/api/plugins/sample/devices?cursor=1"
    );
  });

  it("uses authenticated Core requests and its own product identity", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ ok: true, order: { id: "one" } }), {
          headers: { "Content-Type": "application/json" },
        })
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = createApiClient({ getAuthToken: () => "token" });
    const host = createExtensionHost(client, "sample", (key) => key);
    expect(await host.createOrder("router", {}, "unique-spin")).toEqual({ id: "one" });
    const [, options] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(String(options.body))).toEqual({
      product: "sample:router",
      options: {},
      idempotency_key: "unique-spin",
    });
    expect((options.headers as Headers).get("Authorization")).toBe("Bearer token");
  });

  it("delegates confirmation and notices to the host UI", async () => {
    const notify = vi.fn();
    const confirm = vi.fn(async () => true);
    const host = createExtensionHost(createApiClient(), "sample", (key) => key, "", {
      notify,
      confirm,
    });
    host.notify("Ready");
    expect(await host.confirm("Proceed?")).toBe(true);
    expect(notify).toHaveBeenCalledWith("Ready");
  });

  it("creates a support ticket through the current session without navigating", async () => {
    const fetchMock = vi.fn(async (_url: string, _options: RequestInit) =>
      Response.json({ ok: true, ticket: { ticket_id: 42, category: "sample:connection" } })
    );
    vi.stubGlobal("fetch", fetchMock);
    const host = createExtensionHost(
      createApiClient({ getCsrfToken: () => "session-csrf" }),
      "sample",
      (key) => key
    );
    const draft = {
      subject: "Help",
      body: "The profile fails to update.",
      category: "sample:connection",
      user_id: 17,
    };

    expect(await host.createSupportTicket(draft)).toMatchObject({ ticket_id: 42 });
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/support/tickets");
    expect(options.method).toBe("POST");
    expect(JSON.parse(String(options.body))).toEqual({
      subject: draft.subject,
      body: draft.body,
      category: draft.category,
      body_format: "text",
    });
    expect((options.headers as Headers).get("X-CSRF-Token")).toBe("session-csrf");
  });
});

describe("the files of a customer extension", () => {
  const digest = "a".repeat(64);
  const base = `/api/extensions/assets/sample/${digest}/`;
  const files = (entry: string, style: string) =>
    extensionPackageFilesMatch({
      id: "sample",
      digest,
      entry: base + entry,
      styles: [base + style],
      views: [],
    });

  it("takes the sheets as the server names them: in the Core's cascade layer", () => {
    // backend/config/theme_packages/css.py, THEME_CSS_LAYERS_QUERY.
    expect(files("index.js", "style.css?layers=1")).toBe(true);
    expect(files("index.js", "style.css")).toBe(true);
  });

  it("takes no other query and none on the module", () => {
    expect(files("index.js", "style.css?layers=2")).toBe(false);
    expect(files("index.js", "style.css?x=1?layers=1")).toBe(false);
    expect(files("index.js?layers=1", "style.css")).toBe(false);
  });
});
