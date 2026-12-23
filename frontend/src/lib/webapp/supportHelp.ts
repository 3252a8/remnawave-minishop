import type { components } from "../api/openapi.generated";
import { unitPluralBucket } from "./plurals.js";
import type { Translate } from "./types";

export type HelpTopic = components["schemas"]["PublicHelpTopicOut"];
export type HelpArticle = components["schemas"]["PublicHelpArticleOut"];
export type HelpAction = HelpArticle["action"];
export type SupportHelp = { topics: HelpTopic[]; articles: HelpArticle[] };

/** What the button under an article does; an action missing here cannot be used now. */
export type HelpButton = { label: string; run: () => void };
export type HelpActions = Partial<Record<HelpAction, HelpButton>> & {
  /** Opens the address of a button the owner has made. */
  openLink?: (url: string) => void;
};

export const HELP_QUERY_MIN_LENGTH = 2;
const START_ARTICLES = 3;
const MAX_SUGGESTIONS = 2;

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

const text = (value: unknown): string => (typeof value === "string" ? value : "");

/** The server has checked the address; what it opens is checked once more on this side. */
function helpLink(value: unknown): HelpArticle["link"] {
  const { label, url } = record(value);
  return text(label) && /^(?:https|tg):\/\//i.test(text(url))
    ? { label: text(label), url: text(url) }
    : null;
}

/** Reads the answer of an older or newer server; an article without its topic is dropped. */
export function supportHelpFromPayload(value: unknown): SupportHelp {
  const payload = record(value);
  const articles = (Array.isArray(payload.articles) ? payload.articles : [])
    .map(record)
    .map((item) => ({
      slug: text(item.slug),
      title: text(item.title),
      topic: text(item.topic),
      action: (text(item.action) || "none") as HelpAction,
      link: helpLink(item.link),
      text: text(item.text),
    }))
    .filter((article) => article.slug && article.title);
  const topics = (Array.isArray(payload.topics) ? payload.topics : [])
    .map(record)
    .map((item) => ({ id: text(item.id), title: text(item.title), icon: text(item.icon) }))
    .filter((topic) => topic.id && articles.some((article) => article.topic === topic.id));
  const known = new Set(topics.map((topic) => topic.id));
  return { topics, articles: articles.filter((article) => known.has(article.topic)) };
}

/** The button this customer gets under an article now, if any. */
export function articleButton(article: HelpArticle, actions: HelpActions): HelpButton | undefined {
  if (article.action !== "link") return actions[article.action];
  const { link } = article;
  const { openLink } = actions;
  return link && openLink ? { label: link.label, run: () => openLink(link.url) } : undefined;
}

export function topicArticles(help: SupportHelp, topicId: string): HelpArticle[] {
  return help.articles.filter((article) => article.topic === topicId);
}

export function topicOf(help: SupportHelp, article: HelpArticle): HelpTopic | undefined {
  return help.topics.find((topic) => topic.id === article.topic);
}

export function articleCountLabel(t: Translate, count: number, language: string): string {
  return t(`wa_help_articles_${unitPluralBucket(count, language)}`, { count });
}

/**
 * "Start with these": the first article of every topic, then the second ones. The shop
 * sets them by the order of topics and articles, so there is no list of its own to keep.
 */
export function startArticles(help: SupportHelp, limit = START_ARTICLES): HelpArticle[] {
  const lists = help.topics.map((topic) => topicArticles(help, topic.id));
  const longest = Math.max(0, ...lists.map((list) => list.length));
  const picked: HelpArticle[] = [];
  for (let row = 0; row < longest; row += 1) {
    for (const list of lists) if (list[row]) picked.push(list[row]);
  }
  return picked.slice(0, limit);
}

/** Lower-case words; the Russian letter io is typed as ie by almost everybody. */
function words(value: string): string[] {
  return value
    .toLowerCase()
    .replaceAll("\u0451", "\u0435")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

/** A long word is compared without its ending: "payments" finds "payment" and back. */
function wordStart(word: string): string {
  return word.length < 5 ? word : word.slice(0, Math.max(4, word.length - 2));
}

type IndexedArticle = { article: HelpArticle; title: string[]; body: string[] };
const indexes = new WeakMap<SupportHelp, IndexedArticle[]>();

function indexOf(help: SupportHelp): IndexedArticle[] {
  let index = indexes.get(help);
  if (!index) {
    index = help.articles.map((article) => ({
      article,
      title: words(article.title),
      body: words(article.text),
    }));
    indexes.set(help, index);
  }
  return index;
}

const has = (list: string[], start: string) => list.some((word) => word.startsWith(start));

/** Articles whose title or text has every word of the query; those named by it come first. */
export function searchHelp(help: SupportHelp, query: string): HelpArticle[] {
  const starts = words(query).map(wordStart);
  if (!starts.length) return [];
  return indexOf(help)
    .filter(({ title, body }) => starts.every((start) => has(title, start) || has(body, start)))
    .map(({ article, title }) => ({
      article,
      named: starts.filter((start) => has(title, start)).length,
    }))
    .sort((left, right) => right.named - left.named)
    .map(({ article }) => article);
}

/**
 * Articles to offer while a subject is typed. People write sentences there, so not every
 * word has to match: two words of the title are enough, or one when nothing else was said.
 */
export function suggestHelp(help: SupportHelp, subject: string): HelpArticle[] {
  const starts = [...new Set(words(subject).filter((word) => word.length > 2))].map(wordStart);
  if (!starts.length) return [];
  const needed = Math.min(2, starts.length);
  return indexOf(help)
    .map(({ article, title, body }) => {
      const named = starts.filter((start) => has(title, start)).length;
      const told = starts.filter((start) => !has(title, start) && has(body, start)).length;
      return { article, named, score: named * 2 + told, found: named + told };
    })
    .filter(({ named, found }) => named > 0 && found >= needed)
    .sort((left, right) => right.score - left.score)
    .slice(0, MAX_SUGGESTIONS)
    .map(({ article }) => article);
}
