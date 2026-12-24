import { copyTextToClipboard } from "../../webapp/clipboard.js";
import { adminErrorMessage } from "../errors.js";
import {
  buildAdminDocumentPath,
  buildAdminDocumentsPath,
  unwrap,
  type ApiClient,
  type PostPayload,
} from "../../webapp/publicApi.js";
import type { components } from "../../api/openapi.generated.js";
import type { DocumentKind } from "../documentForm.js";
import { SUPPORT_HELP_CHANGED_EVENT } from "../../webapp/supportHelpEvent.js";
import {
  applyLayout,
  layoutOf,
  type HelpGroup,
  type HelpLayout,
  type HelpTopic,
} from "../helpLayout.js";
import { atPlural } from "../plural.js";
import { defineRawStateProperty } from "./rawStateProperty.js";

type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type AdminDocumentsApi = ApiClient["api"];

export type AdminDocumentRole = components["schemas"]["AdminDocumentOut"]["role"];
export type AdminDocumentDraft = components["schemas"]["AdminDocumentCreateBody"];
export type AdminDocument = components["schemas"]["AdminDocumentOut"];

export type DocumentsTab = "help" | "documents";

/** What the editor shows: the choice of a kind first, or the form of one of them. */
export type DocumentEditor = {
  step: "choice" | DocumentKind;
  /** The document being changed; a new one without it. */
  document: AdminDocument | null;
  /** The topic a new article starts in. */
  topic: string;
};

type DocumentsState = {
  documentsTab: DocumentsTab;
  helpTopics: HelpTopic[];
  documentEditor: DocumentEditor | null;
  documents: AdminDocument[];
  documentsLoading: boolean;
  documentsSaving: boolean;
};
type DocumentsStoreOptions = {
  api: AdminDocumentsApi;
  at: TranslateFn;
  onToast: ToastFn;
};
export type DocumentsStore = DocumentsState & {
  closeDocumentEditor: () => void;
  loadDocuments: () => Promise<void>;
  openCreateDocument: () => void;
  /** Opens the form of one kind at once, where the choice is already made. */
  openCreateKind: (kind: DocumentKind, topic?: string) => void;
  openEditDocument: (document: AdminDocument) => void;
  createDocument: (draft: AdminDocumentDraft) => Promise<AdminDocument | null>;
  updateDocument: (
    previousSlug: string,
    draft: AdminDocumentDraft
  ) => Promise<AdminDocument | null>;
  deleteDocument: (document: AdminDocument) => Promise<boolean>;
  copyToClipboard: (value: string) => Promise<void>;
  /** Shows the new order at once and saves it; the server's list comes back on a refusal. */
  saveHelpGroups: (groups: HelpGroup[]) => Promise<boolean>;
  switchHelpArticle: (document: AdminDocument, enabled: boolean) => Promise<void>;
  addHelpStarters: (language: string) => Promise<void>;
};

function sortedDocuments(source: AdminDocument[]): AdminDocument[] {
  return [...source].sort(
    (left, right) =>
      (left.group_title || "").localeCompare(right.group_title || "") ||
      left.sort_order - right.sort_order ||
      left.title.localeCompare(right.title)
  );
}

export function defaultAdminDocumentDraft(): AdminDocumentDraft {
  return {
    title: "",
    slug: "",
    markdown: "",
    role: "none",
    show_in_settings: false,
    show_in_sidebar: false,
    group_title: null,
    sort_order: 0,
  };
}

export function createDocumentsStore({ api, at, onToast }: DocumentsStoreOptions): DocumentsStore {
  let documents = $state.raw<AdminDocument[]>([]);
  let helpTopics = $state.raw<HelpTopic[]>([]);
  /** The list an order is made from: the server refuses one made from an outdated list. */
  let helpRevision = "";
  let layoutInFlight: Promise<boolean> | null = null;
  let layoutWaiting: HelpLayout | null = null;
  const state = $state<Omit<DocumentsState, "documents" | "helpTopics">>({
    documentsTab: "help",
    documentEditor: null,
    documentsLoading: false,
    documentsSaving: false,
  });
  const store = Object.create(state) as DocumentsStore;
  defineRawStateProperty(store, "documents", {
    get: () => documents,
    set: (value) => {
      documents = value;
    },
  });
  defineRawStateProperty(store, "helpTopics", {
    get: () => helpTopics,
    set: (value) => {
      helpTopics = value;
    },
  });

  function showList(payload: components["schemas"]["AdminDocumentsOut"]): void {
    documents = sortedDocuments(payload.documents);
    helpTopics = payload.help_topics || [];
    helpRevision = payload.help_revision || "";
  }

  /**
   * Topics and places after an article was saved or deleted. They are read again rather
   * than worked out here: a revision must never be newer than the list on the screen.
   */
  async function refreshHelp(): Promise<void> {
    try {
      const list = unwrap(await api(buildAdminDocumentsPath()));
      if (!layoutInFlight) showList(list);
    } catch (failure) {
      onToast(
        adminErrorMessage(failure, at, at("documents_load_failed", {}, "Could not load documents"))
      );
    }
  }

  const inHelp = (slug: string) => documents.some((item) => item.slug === slug && item.help);

  /** The app behind the panel keeps the help it loaded; let it ask again. */
  function helpChanged(): void {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(SUPPORT_HELP_CHANGED_EVENT));
    }
  }

  async function loadDocuments(): Promise<void> {
    state.documentsLoading = true;
    try {
      showList(unwrap(await api(buildAdminDocumentsPath())));
    } catch (failure) {
      onToast(
        adminErrorMessage(failure, at, at("documents_load_failed", {}, "Could not load documents"))
      );
    } finally {
      state.documentsLoading = false;
    }
  }

  function openCreateDocument(): void {
    state.documentEditor = { step: "choice", document: null, topic: "" };
  }

  function openCreateKind(kind: DocumentKind, topic = ""): void {
    state.documentEditor = { step: kind, document: null, topic };
  }

  function openEditDocument(document: AdminDocument): void {
    state.documentEditor = { step: document.help ? "article" : "document", document, topic: "" };
  }

  function closeDocumentEditor(): void {
    state.documentEditor = null;
  }

  function storeDocument(document: AdminDocument, previousSlug = document.slug): void {
    documents = sortedDocuments([
      ...documents.filter((item) => item.slug !== previousSlug && item.slug !== document.slug),
      document,
    ]);
    helpChanged();
  }

  const savedMessage = (document: AdminDocument) =>
    document.help
      ? at("help_article_saved", {}, "Article saved")
      : at("documents_saved", {}, "Document saved");

  async function createDocument(draft: AdminDocumentDraft): Promise<AdminDocument | null> {
    state.documentsSaving = true;
    // An order on its way names the articles of its moment: let it land first.
    await layoutInFlight;
    try {
      const payload = draft satisfies PostPayload<"/api/admin/documents">;
      const document = unwrap(
        await api<"/admin/documents", { method: "POST"; body: string }>(buildAdminDocumentsPath(), {
          method: "POST",
          body: JSON.stringify(payload),
        })
      );
      storeDocument(document);
      if (document.help) await refreshHelp();
      onToast(savedMessage(document));
      return document;
    } catch (failure) {
      onToast(
        adminErrorMessage(failure, at, at("documents_save_failed", {}, "Could not save document"))
      );
      return null;
    } finally {
      state.documentsSaving = false;
    }
  }

  async function updateDocument(
    previousSlug: string,
    draft: AdminDocumentDraft
  ): Promise<AdminDocument | null> {
    state.documentsSaving = true;
    // An order on its way names the articles of its moment: let it land first.
    await layoutInFlight;
    try {
      const payload = draft satisfies components["schemas"]["AdminDocumentUpdateBody"];
      const document = unwrap(
        await api<ReturnType<typeof buildAdminDocumentPath>, { method: "PUT"; body: string }>(
          buildAdminDocumentPath(previousSlug),
          { method: "PUT", body: JSON.stringify(payload) }
        )
      );
      const placed = Boolean(document.help) || inHelp(previousSlug);
      storeDocument(document, previousSlug);
      if (placed) await refreshHelp();
      onToast(savedMessage(document));
      return document;
    } catch (failure) {
      onToast(
        adminErrorMessage(failure, at, at("documents_save_failed", {}, "Could not save document"))
      );
      return null;
    } finally {
      state.documentsSaving = false;
    }
  }

  async function deleteDocument(document: AdminDocument): Promise<boolean> {
    state.documentsSaving = true;
    // An order on its way names the articles of its moment: let it land first.
    await layoutInFlight;
    try {
      unwrap(await api(buildAdminDocumentPath(document.slug), { method: "DELETE" }));
      documents = documents.filter((item) => item.slug !== document.slug);
      helpChanged();
      if (document.help) await refreshHelp();
      onToast(
        document.help
          ? at("help_article_deleted", {}, "Article deleted")
          : at("documents_deleted", {}, "Document deleted")
      );
      return true;
    } catch (failure) {
      onToast(
        adminErrorMessage(
          failure,
          at,
          at("documents_delete_failed", {}, "Could not delete document")
        )
      );
      return false;
    } finally {
      state.documentsSaving = false;
    }
  }

  async function copyToClipboard(value: string): Promise<void> {
    if (await copyTextToClipboard(value)) {
      onToast(at("documents_url_copied", {}, "Document URL copied"));
    } else {
      onToast(at("documents_url_copy_failed", {}, "Could not copy document URL"));
    }
  }

  async function sendLayout(topics: HelpLayout): Promise<boolean> {
    try {
      const payload = {
        topics,
        revision: helpRevision,
      } satisfies components["schemas"]["AdminHelpLayoutBody"];
      const saved = unwrap(
        await api<"/admin/help", { method: "PUT"; body: string }>("/admin/help", {
          method: "PUT",
          body: JSON.stringify(payload),
        })
      );
      // A newer order is already on the screen and on its way, made on top of this one.
      if (layoutWaiting) helpRevision = saved.help_revision;
      else showList(saved);
      helpChanged();
      return true;
    } catch (failure) {
      layoutWaiting = null;
      onToast(
        adminErrorMessage(failure, at, at("help_layout_failed", {}, "Could not save the order"))
      );
      await loadDocuments();
      return false;
    }
  }

  function saveHelpGroups(groups: HelpGroup[]): Promise<boolean> {
    const next = applyLayout(groups, documents);
    helpTopics = next.topics;
    documents = next.documents;
    layoutWaiting = layoutOf(groups);
    // One request at a time: holding an arrow key must not let an older order win.
    layoutInFlight ??= (async () => {
      let saved = true;
      while (layoutWaiting) {
        const topics = layoutWaiting;
        layoutWaiting = null;
        saved = await sendLayout(topics);
      }
      layoutInFlight = null;
      return saved;
    })();
    return layoutInFlight;
  }

  async function switchHelpArticle(document: AdminDocument, enabled: boolean): Promise<void> {
    const show = (value: boolean) => {
      documents = documents.map((item) =>
        item.slug === document.slug && item.help
          ? { ...item, help: { ...item.help, enabled: value } }
          : item
      );
    };
    show(enabled);
    try {
      const payload = {
        slug: document.slug,
        enabled,
      } satisfies components["schemas"]["AdminHelpArticleSwitchBody"];
      unwrap(
        await api<"/admin/help/articles", { method: "PUT"; body: string }>("/admin/help/articles", {
          method: "PUT",
          body: JSON.stringify(payload),
        })
      );
      helpChanged();
    } catch (failure) {
      show(!enabled);
      onToast(
        adminErrorMessage(failure, at, at("help_switch_failed", {}, "Could not switch the article"))
      );
    }
  }

  async function addHelpStarters(language: string): Promise<void> {
    state.documentsSaving = true;
    // An order on its way names the articles of its moment: let it land first.
    await layoutInFlight;
    try {
      const payload = { language } satisfies PostPayload<"/api/admin/help/starters">;
      const result = unwrap(
        await api<"/admin/help/starters", { method: "POST"; body: string }>(
          "/admin/help/starters",
          { method: "POST", body: JSON.stringify(payload) }
        )
      );
      showList(result);
      onToast(
        result.added
          ? atPlural(at, "help_starters_added", result.added)
          : at("help_starters_none", {}, "All ready articles are already added")
      );
    } catch (failure) {
      onToast(
        adminErrorMessage(
          failure,
          at,
          at("help_starters_failed", {}, "Could not add the ready articles")
        )
      );
    } finally {
      state.documentsSaving = false;
    }
  }

  return Object.assign(store, {
    saveHelpGroups,
    switchHelpArticle,
    addHelpStarters,
    closeDocumentEditor,
    loadDocuments,
    openCreateDocument,
    openCreateKind,
    openEditDocument,
    createDocument,
    updateDocument,
    deleteDocument,
    copyToClipboard,
  });
}
