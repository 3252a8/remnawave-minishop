import type { components } from "../api/openapi.generated";
import { documentSlug } from "./documentSlug";

type Schemas = components["schemas"];
export type HelpTopic = Schemas["AdminHelpTopicOut"];
export type HelpDocument = Schemas["AdminDocumentOut"];
export type HelpAction = NonNullable<HelpDocument["help"]>["action"];
export type HelpLayout = Schemas["AdminHelpLayoutBody"]["topics"];
export type HelpGroup = { topic: HelpTopic; articles: HelpDocument[] };

export const HELP_ACTIONS: HelpAction[] = [
  "none",
  "install",
  "renew",
  "traffic",
  "devices",
  "payments",
];
export const DEFAULT_HELP_ICON = "CircleQuestionMark";
export const MAX_HELP_TOPICS = 30;
const MAX_TOPIC_ID_LENGTH = 40;

export function helpGroups(topics: HelpTopic[], documents: HelpDocument[]): HelpGroup[] {
  return topics.map((topic) => ({
    topic,
    articles: documents
      .filter((document) => document.help?.topic === topic.id)
      .sort((left, right) => (left.help?.position ?? 0) - (right.help?.position ?? 0)),
  }));
}

/**
 * A document has a place among the documents when it is not an article, or when it is
 * also a legal page or stands in the settings or the public navigation.
 */
export function isPlainDocument(document: HelpDocument): boolean {
  return (
    !document.help ||
    document.role !== "none" ||
    document.show_in_settings ||
    document.show_in_sidebar
  );
}

export function layoutOf(groups: HelpGroup[]): HelpLayout {
  return groups.map(({ topic, articles }) => ({
    ...topic,
    articles: articles.map((article) => article.slug),
  }));
}

/** Topics and documents after a move, before the server has answered. */
export function applyLayout(
  groups: HelpGroup[],
  documents: HelpDocument[]
): { topics: HelpTopic[]; documents: HelpDocument[] } {
  const places = new Map<string, { topic: string; position: number }>();
  for (const { topic, articles } of groups) {
    for (const article of articles) {
      places.set(article.slug, { topic: topic.id, position: places.size });
    }
  }
  return {
    topics: groups.map((group) => group.topic),
    documents: documents.map((document) => {
      const place = places.get(document.slug);
      return place && document.help
        ? { ...document, help: { ...document.help, ...place } }
        : document;
    }),
  };
}

/** One list for the sortable: a topic's heading, then its articles, then the next topic. */
export type HelpRow =
  | { kind: "topic"; key: string; topic: HelpTopic; count: number }
  | { kind: "article"; key: string; article: HelpDocument; last: boolean };

export function helpRows(groups: HelpGroup[]): HelpRow[] {
  return groups.flatMap<HelpRow>(({ topic, articles }) => [
    { kind: "topic", key: `topic:${topic.id}`, topic, count: articles.length },
    ...articles.map<HelpRow>((article, index) => ({
      kind: "article",
      key: `article:${article.slug}`,
      article,
      last: index === articles.length - 1,
    })),
  ]);
}

/** Where a topic may land: before a topic above it or after the last row of one below. */
function topicPlaces(rows: HelpRow[], from: number): number[] {
  const starts = rows.flatMap((row, index) => (row.kind === "topic" ? [index] : []));
  return starts.map((start, order) =>
    start <= from ? start : (starts[order + 1] ?? rows.length) - 1
  );
}

/** The allowed place nearest to the one a row is dragged over. */
export function nearestRow(rows: HelpRow[], from: number, to: number): number {
  if (rows[from].kind === "article") return Math.max(1, to);
  return topicPlaces(rows, from).reduce((best, place) =>
    Math.abs(place - to) < Math.abs(best - to) ? place : best
  );
}

/** Where an arrow key takes a row, or null at the edge. */
export function nextRow(rows: HelpRow[], index: number, direction: 1 | -1): number | null {
  if (rows[index].kind === "article") {
    const next = index + direction;
    return next < 1 || next >= rows.length ? null : next;
  }
  const places = topicPlaces(rows, index);
  return places[places.indexOf(index) + direction] ?? null;
}

function moved<T>(list: T[], from: number, to: number): T[] {
  const rest = [...list.slice(0, from), ...list.slice(from + 1)];
  return [...rest.slice(0, to), list[from], ...rest.slice(to)];
}

/** Groups after the row at `from` has taken the place `to`; both as the two above count. */
export function moveRow(groups: HelpGroup[], from: number, to: number): HelpGroup[] {
  const rows = helpRows(groups);
  const row = rows[from];
  if (row.kind === "topic") {
    const order = groups.findIndex((group) => group.topic.id === row.topic.id);
    const target = topicPlaces(rows, from).indexOf(to);
    if (target < 0 || target === order) return groups;
    return moved(groups, order, target);
  }
  const next: HelpGroup[] = [];
  for (const item of moved(rows, from, Math.max(1, to))) {
    if (item.kind === "topic") next.push({ topic: item.topic, articles: [] });
    else next[next.length - 1].articles.push(item.article);
  }
  return next;
}

/** A free id for a new topic; it becomes the end of the topic's address. */
export function helpTopicId(title: string, topics: HelpTopic[]): string {
  const base =
    documentSlug(title).replaceAll("/", "-").slice(0, MAX_TOPIC_ID_LENGTH).replace(/-+$/, "") ||
    "topic";
  const taken = new Set(topics.map((topic) => topic.id));
  let id = base;
  for (let suffix = 2; taken.has(id); suffix += 1) id = `${base}-${suffix}`;
  return id;
}

export function topicTitleTaken(title: string, topics: HelpTopic[], own = ""): boolean {
  const name = title.trim().toLowerCase();
  return topics.some((topic) => topic.id !== own && topic.title.toLowerCase() === name);
}
