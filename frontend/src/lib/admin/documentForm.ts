import type { components } from "../api/openapi.generated";
import { documentSlug } from "./documentSlug";
import {
  DEFAULT_HELP_ICON,
  helpTopicId,
  topicTitleTaken,
  type HelpAction,
  type HelpDocument,
  type HelpTopic,
} from "./helpLayout";
import { helpButtonLink } from "./helpButton";

export type DocumentKind = "article" | "document";
export type DocumentDraft = components["schemas"]["AdminDocumentCreateBody"];

/** Everything both forms hold, so a change of the kind loses nothing that was typed. */
export type DocumentForm = {
  title: string;
  slug: string;
  /** The address follows the title until it is edited. */
  slugEdited: boolean;
  markdown: string;
  role: DocumentDraft["role"];
  groupTitle: string;
  sortOrder: string;
  showInSettings: boolean;
  showInSidebar: boolean;
  /** The chosen topic; empty stands for a new one named in `newTopic`. */
  topic: string;
  newTopic: string;
  newTopicIcon: string;
  action: HelpAction;
  linkLabel: string;
  linkUrl: string;
  shown: boolean;
};

export type DocumentFormErrors = Partial<
  Record<"title" | "slug" | "topic" | "markdown" | "linkLabel" | "linkUrl", string>
>;

export function documentForm(
  document: HelpDocument | null,
  topics: HelpTopic[],
  topic = ""
): DocumentForm {
  return {
    title: document?.title ?? "",
    slug: document?.slug ?? "",
    slugEdited: Boolean(document),
    markdown: document?.markdown ?? "",
    role: document?.role ?? "none",
    groupTitle: document?.group_title ?? "",
    sortOrder: String(document?.sort_order ?? 0),
    showInSettings: Boolean(document?.show_in_settings),
    showInSidebar: Boolean(document?.show_in_sidebar),
    topic: document?.help?.topic || topic || topics[0]?.id || "",
    newTopic: "",
    newTopicIcon: DEFAULT_HELP_ICON,
    action: document?.help?.action ?? "none",
    linkLabel: document?.help?.link?.label ?? "",
    linkUrl: document?.help?.link?.url ?? "",
    shown: document?.help?.enabled ?? true,
  };
}

export const normalizedSlug = (slug: string) => slug.trim().toLowerCase().replace(/^\/+/, "");

/** An address made of the title that no other document has. */
export function freeSlug(title: string, kind: DocumentKind, taken: string[]): string {
  if (!title.trim()) return "";
  // Leave room for a numeric suffix in both the last segment and the whole address.
  const base =
    documentSlug(title)
      .split("/")
      .map((part) => part.slice(0, 56).replace(/-+$/, ""))
      .join("/")
      .slice(0, 248)
      .replace(/[-/]+$/, "") || (kind === "article" ? "article" : "page");
  let slug = base;
  for (let suffix = 2; taken.includes(slug); suffix += 1) slug = `${base}-${suffix}`;
  return slug;
}

const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,63}(?:\/[a-z0-9][a-z0-9-]{0,63})*$/;

/** What stops the form from being saved, as admin locale keys next to their fields. */
export function documentFormErrors(
  form: DocumentForm,
  kind: DocumentKind,
  topics: HelpTopic[],
  taken: string[]
): DocumentFormErrors {
  const errors: DocumentFormErrors = {};
  const slug = normalizedSlug(form.slug);
  if (!form.title.trim())
    errors.title = kind === "article" ? "help_title_required" : "documents_title_required";
  if (!slug) {
    // Without a title there is nothing to make an address of: one message is enough.
    if (!errors.title) errors.slug = "documents_address_required";
  } else if (slug.length > 256 || !SLUG_RE.test(slug)) errors.slug = "documents_address_invalid";
  else if (taken.includes(slug)) errors.slug = "documents_address_taken";
  if (kind === "document") return errors;

  if (!form.topic) {
    if (!form.newTopic.trim()) errors.topic = "help_topic_name_required";
    else if (topicTitleTaken(form.newTopic, topics)) errors.topic = "help_topic_name_taken";
  }
  if (form.shown && !form.markdown.trim()) errors.markdown = "help_text_required";
  if (form.action === "link") {
    if (!form.linkLabel.trim()) errors.linkLabel = "help_link_label_required";
    if (!helpButtonLink(form.linkUrl)) errors.linkUrl = "help_link_url_invalid";
  }
  return errors;
}

/** The place of an article in the help; a topic named in the form is created with it. */
function articlePlace(form: DocumentForm, topics: HelpTopic[]): DocumentDraft["help"] {
  const name = form.newTopic.trim();
  return {
    topic: form.topic || helpTopicId(name, topics),
    ...(!form.topic && { new_topic: { title: name, icon: form.newTopicIcon } }),
    action: form.action,
    enabled: form.shown,
    link:
      form.action === "link"
        ? { label: form.linkLabel.trim(), url: helpButtonLink(form.linkUrl) ?? "" }
        : null,
  };
}

/**
 * The request for a form without errors. `savedKind` is what the page was when the form was
 * opened. A page that is and stays a document says nothing about the help: somebody else may
 * have moved it there since, and a correction of its text must not take it out.
 */
export function documentDraft(
  form: DocumentForm,
  kind: DocumentKind,
  topics: HelpTopic[],
  savedKind: DocumentKind | null
): DocumentDraft {
  const order = Number(form.sortOrder);
  return {
    title: form.title.trim(),
    slug: normalizedSlug(form.slug),
    markdown: form.markdown,
    role: form.role,
    show_in_settings: form.showInSettings,
    show_in_sidebar: form.showInSidebar,
    group_title: form.groupTitle.trim() || null,
    sort_order: Number.isFinite(order) ? Math.trunc(order) : 0,
    ...(kind === "article" && { help: articlePlace(form, topics) }),
    ...(kind === "document" && savedKind === "article" && { help: null }),
  };
}
