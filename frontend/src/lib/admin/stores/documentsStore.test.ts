import { describe, expect, it, vi } from "vitest";

import { createDocumentsStore, defaultAdminDocumentDraft } from "./documentsStore.svelte.js";

const at = (_key: string, _params?: Record<string, unknown>, fallback?: string): string =>
  fallback || "";

describe("documentsStore", () => {
  it("loads documents in their group and display order", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      documents: [
        {
          title: "Terms",
          slug: "terms",
          markdown: "# Terms",
          role: "user_agreement",
          show_in_settings: true,
          show_in_sidebar: true,
          group_title: "Legal",
          sort_order: 20,
        },
        {
          title: "About",
          slug: "about",
          markdown: "# About",
          role: "none",
          show_in_settings: false,
          show_in_sidebar: false,
          group_title: "",
          sort_order: 0,
        },
      ],
    });
    const store = createDocumentsStore({ api, at, onToast: vi.fn() });

    await store.loadDocuments();

    expect(api).toHaveBeenCalledWith("/admin/documents");
    expect(store.documents.map((document) => document.slug)).toEqual(["about", "terms"]);
    expect(store.documents[0].role).toBe("none");
    expect(store.documents[0].group_title).toBe("");

    store.openEditDocument(store.documents[0]);
    expect(store.documentEditor).toMatchObject({ step: "document", document: { slug: "about" } });

    store.openCreateDocument();
    expect(store.documentEditor).toEqual({ step: "choice", document: null, topic: "" });
    store.openCreateKind("article", "connect");
    expect(store.documentEditor).toEqual({ step: "article", document: null, topic: "connect" });

    store.closeDocumentEditor();
    expect(store.documentEditor).toBeNull();
  });

  it("replaces the prior slug after an edited document is saved", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        documents: [
          {
            title: "Policy",
            slug: "policy",
            markdown: "# Policy",
            role: "privacy_policy",
            show_in_settings: true,
            show_in_sidebar: false,
            group_title: "Legal",
            sort_order: 0,
          },
        ],
      })
      .mockResolvedValueOnce({
        ok: true,
        title: "Privacy policy",
        slug: "privacy-policy",
        markdown: "# Privacy",
        role: "privacy_policy",
        show_in_settings: true,
        show_in_sidebar: true,
        group_title: "Legal",
        sort_order: 1,
      });
    const onToast = vi.fn();
    const store = createDocumentsStore({ api, at, onToast });
    await store.loadDocuments();

    const draft = {
      ...defaultAdminDocumentDraft(),
      title: "Privacy policy",
      slug: "privacy-policy",
      markdown: "# Privacy",
      role: "privacy_policy" as const,
      show_in_settings: true,
      show_in_sidebar: true,
      group_title: "Legal",
      sort_order: 1,
    };
    await store.updateDocument("policy", draft);

    expect(api).toHaveBeenLastCalledWith("/admin/documents/policy", {
      method: "PUT",
      body: JSON.stringify(draft),
    });
    expect(store.documents).toHaveLength(1);
    expect(store.documents[0]).toMatchObject({ slug: "privacy-policy", show_in_sidebar: true });
    expect(onToast).toHaveBeenLastCalledWith("Document saved");
  });

  describe("help", () => {
    const topics = [
      { id: "a", title: "A", icon: "Plug" },
      { id: "b", title: "B", icon: "Plug" },
    ];
    const article = (enabled = false) => ({
      ...defaultAdminDocumentDraft(),
      slug: "one",
      title: "One",
      help: {
        topic: "a",
        action: "none" as const,
        link: null,
        enabled,
        position: 0,
        helped: 0,
        wrote: 0,
      },
    });
    const list = (order = topics) => ({ ok: true, documents: [article()], help_topics: order });
    const groups = (order: typeof topics, documents: ReturnType<typeof article>[]) =>
      order.map((topic) => ({
        topic,
        articles: documents.filter((item) => item.help.topic === topic.id),
      }));

    it("saves only the latest order while a request is on its way", async () => {
      const answers: ((value: unknown) => void)[] = [];
      const api = vi
        .fn()
        .mockResolvedValueOnce(list())
        .mockImplementation(() => new Promise((resolve) => answers.push(resolve)));
      const store = createDocumentsStore({ api, at, onToast: vi.fn() });
      await store.loadDocuments();
      const [a, b] = topics;

      const saved = store.saveHelpGroups(groups([b, a], [article()]));
      void store.saveHelpGroups(groups([a, b], [article()]));
      void store.saveHelpGroups(groups([b, a], [article()]));
      expect(store.helpTopics.map((topic) => topic.id)).toEqual(["b", "a"]);
      answers[0](list([a, b]));
      await vi.waitFor(() => expect(answers).toHaveLength(2));
      expect(store.helpTopics.map((topic) => topic.id)).toEqual(["b", "a"]);
      answers[1](list([b, a]));

      expect(await saved).toBe(true);
      expect(api).toHaveBeenCalledTimes(3);
      const [path, options] = api.mock.lastCall as [string, { method: string; body: string }];
      expect([path, options.method]).toEqual(["/admin/help", "PUT"]);
      expect(JSON.parse(options.body).topics.map((topic: { id: string }) => topic.id)).toEqual([
        "b",
        "a",
      ]);
    });

    it("returns to the stored list when an order is refused", async () => {
      const api = vi
        .fn()
        .mockResolvedValueOnce(list())
        .mockResolvedValueOnce({ ok: false, error: "help_changed" })
        .mockResolvedValueOnce(list());
      const onToast = vi.fn();
      const store = createDocumentsStore({ api, at, onToast });
      await store.loadDocuments();

      expect(await store.saveHelpGroups(groups([topics[1], topics[0]], [article()]))).toBe(false);
      expect(store.helpTopics.map((topic) => topic.id)).toEqual(["a", "b"]);
      expect(onToast).toHaveBeenCalledTimes(1);
    });

    it("switches an article at once and back after a failure", async () => {
      const api = vi
        .fn()
        .mockResolvedValueOnce(list())
        .mockResolvedValueOnce({ ok: true, slug: "one", enabled: true })
        .mockRejectedValueOnce(new Error("down"));
      const store = createDocumentsStore({ api, at, onToast: vi.fn() });
      await store.loadDocuments();
      store.openEditDocument(store.documents[0]);
      expect(store.documentEditor?.step).toBe("article");

      await store.switchHelpArticle(store.documents[0], true);
      expect(store.documents[0].help?.enabled).toBe(true);
      const failed = store.switchHelpArticle(store.documents[0], false);
      expect(store.documents[0].help?.enabled).toBe(false);
      await failed;
      expect(store.documents[0].help?.enabled).toBe(true);
    });
  });
});
