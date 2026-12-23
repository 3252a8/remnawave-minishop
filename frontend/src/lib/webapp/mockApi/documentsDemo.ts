import en from "../../../../../locales/en.json";
import ru from "../../../../../locales/ru.json";
import type { components } from "$lib/api/openapi.generated";
import { jsonBody } from "../demoMockRuntime.js";
import type { DemoRecord } from "./dataset";
import { SUPPORT_HELP_CHANGED_EVENT } from "../supportHelpEvent";
import { loadDemoDocuments, storeDemoDocuments } from "./documentsState";

type Schemas = components["schemas"];
type Topic = Schemas["AdminHelpTopicOut"];
type Counts = { helped: number; wrote: number };
/** The counts of an article and which of them the demo's own customer is already in. */
type Answers = Record<string, Counts & { mine?: (keyof Counts)[] }>;
type Placement = Omit<
  NonNullable<Schemas["AdminDocumentOut"]["help"]>,
  "position" | keyof Counts
> & { slug: string };
type Help = { topics: Topic[]; articles: Placement[] };
type Shop = { documents: Map<string, DemoRecord>; help: Help };

const HELP_STORAGE_KEY = "minishop-demo-help";
/** On its own: an answer of a customer does not change the help itself. */
const ANSWERS_STORAGE_KEY = "minishop-demo-help-answers";
const TOPICS = [
  ["connect", "Plug"],
  ["payment", "CreditCard"],
  ["devices", "Smartphone"],
  ["traffic", "Gauge"],
] as const;
// The same ready articles the shop adds (backend/bot/services/help_starters.py).
const STARTERS: [key: string, slug: string, topic: string, action: Placement["action"]][] = [
  ["install", "how-to-connect", "connect", "install"],
  ["nosites", "sites-do-not-open", "connect", "none"],
  ["move", "move-to-another-device", "connect", "devices"],
  ["renew", "renew-subscription", "payment", "renew"],
  ["failed", "payment-not-credited", "payment", "payments"],
  ["limit", "disconnect-a-device", "devices", "devices"],
  ["count", "what-counts-as-traffic", "traffic", "traffic"],
  ["slow", "slow-connection", "traffic", "none"],
];

// Believable answers of the other customers of the demo shop.
const ANSWERS: Answers = {
  "how-to-connect": { helped: 1284, wrote: 37 },
  "sites-do-not-open": { helped: 312, wrote: 58 },
  "move-to-another-device": { helped: 146, wrote: 4 },
  "renew-subscription": { helped: 97, wrote: 6 },
  "payment-not-credited": { helped: 24, wrote: 19 },
  "disconnect-a-device": { helped: 63, wrote: 2 },
  "what-counts-as-traffic": { helped: 41, wrote: 0 },
};

/** Only where the browser keeps nothing: otherwise another tab may have changed the shop. */
let memory: Shop | null = null;
let answersMemory: Answers | null = null;

// The owner and the customer are often two tabs of the demo: a change in one of them
// reaches the other at once, as it does inside one tab.
if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("storage", (event) => {
    if (event.key === HELP_STORAGE_KEY || event.key === null)
      window.dispatchEvent(new CustomEvent(SUPPORT_HELP_CHANGED_EVENT));
  });
}

function addStarters(shop: Shop, language: string, enabled: boolean): number {
  const texts = (language === "ru" ? ru : en) as Record<string, string>;
  const word = (key: string) => texts[`admin_help_starter_${key}`];
  const taken = new Set([...shop.documents.values()].map((item) => String(item.title)));
  let added = 0;
  for (const [key, slug, topic, action] of STARTERS) {
    const title = word(`${key}_title`);
    if (shop.documents.has(slug) || taken.has(title)) continue;
    if (!shop.help.topics.some((item) => item.id === topic)) {
      const icon = TOPICS.find(([id]) => id === topic)?.[1] ?? "CircleQuestionMark";
      shop.help.topics.push({ id: topic, title: word(`topic_${topic}`), icon });
    }
    shop.documents.set(slug, {
      title,
      slug,
      markdown: word(`${key}_text`),
      role: "none",
      show_in_settings: false,
      show_in_sidebar: false,
      group_title: null,
      sort_order: 0,
    });
    shop.help.articles.push({ slug, topic, action, link: null, enabled });
    added += 1;
  }
  return added;
}

function storedHelp(): Help | null {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(HELP_STORAGE_KEY) || "null");
    const help = value as Help | null;
    return help && Array.isArray(help.topics) && Array.isArray(help.articles) ? help : null;
  } catch {
    return null;
  }
}

/** Until something is changed the ready articles follow the language of the demo. */
function shopNow(language: string): Shop {
  if (memory) return memory;
  const documents = loadDemoDocuments();
  const help = storedHelp();
  if (help) return { documents, help };
  const shop: Shop = { documents, help: { topics: [], articles: [] } };
  addStarters(shop, language, true);
  return shop;
}

function store(shop: Shop): void {
  // The documents go first: the other tab is told about the help and then reads both.
  storeDemoDocuments(shop.documents);
  try {
    window.localStorage.setItem(HELP_STORAGE_KEY, JSON.stringify(shop.help));
    memory = null;
  } catch {
    memory = shop;
  }
}

function answersNow(): Answers {
  if (answersMemory) return answersMemory;
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(ANSWERS_STORAGE_KEY) || "null");
    if (value && typeof value === "object" && !Array.isArray(value)) return value as Answers;
  } catch {
    // The numbers of the demo start over.
  }
  return structuredClone(ANSWERS);
}

function storeAnswers(answers: Answers): void {
  try {
    window.localStorage.setItem(ANSWERS_STORAGE_KEY, JSON.stringify(answers));
    answersMemory = null;
  } catch {
    answersMemory = answers;
  }
}

function countAnswer(slug: string, kind: keyof Counts): void {
  const answers = answersNow();
  const { mine = [], ...counts } = answers[slug] ?? { helped: 0, wrote: 0 };
  if (mine.includes(kind)) return;
  answers[slug] = { ...counts, [kind]: counts[kind] + 1, mine: [...mine, kind] };
  storeAnswers(answers);
}

/** The answers follow a renamed document and leave with a deleted one. */
function moveAnswers(slug: string, next = ""): void {
  const { [slug]: moved, ...rest } = answersNow();
  if (moved) storeAnswers(next ? { ...rest, [next]: moved } : rest);
}

function adminDocument(shop: Shop, document: DemoRecord): DemoRecord {
  const position = shop.help.articles.findIndex((item) => item.slug === document.slug);
  if (position < 0) return { ...document, help: null };
  const { slug: _slug, ...placement } = shop.help.articles[position];
  const { helped = 0, wrote = 0 } = answersNow()[String(document.slug)] ?? {};
  return { ...document, help: { ...placement, position, helped, wrote } };
}

function adminList(shop: Shop): DemoRecord {
  return {
    ok: true,
    documents: [...shop.documents.values()].map((document) => adminDocument(shop, document)),
    help_topics: shop.help.topics,
    help_revision: helpRevision(shop.help),
  };
}

/** Changes with the topics and the places of articles, as the shop's own one does. */
const helpRevision = ({ topics, articles }: Help): string =>
  JSON.stringify([topics, articles.map(({ slug, topic }) => [slug, topic])]);

type NewPlacement = Omit<Placement, "slug"> & {
  new_topic?: Schemas["AdminHelpNewTopicBody"] | null;
};

/** The place named in a request; a new topic is added to the shop on the way. */
function placementOf(help: Help, { new_topic, ...place }: NewPlacement): Omit<Placement, "slug"> {
  if (!new_topic) return place;
  const { title, icon } = new_topic;
  const same = help.topics.find((item) => item.title.toLowerCase() === title.toLowerCase());
  if (same) return { ...place, topic: same.id };
  let id = place.topic;
  for (let suffix = 2; help.topics.some((item) => item.id === id); suffix += 1)
    id = `${place.topic}-${suffix}`;
  help.topics.push({ id, title, icon });
  return { ...place, topic: id };
}

function saveDocument(shop: Shop, body: DemoRecord, previous = ""): DemoRecord {
  const { help: requested, ...document } = body as DemoRecord & { help?: NewPlacement | null };
  const slug = String(document.slug || previous);
  if (slug !== previous && shop.documents.has(slug))
    return { ok: false, error: "document_conflict" };
  if (requested?.enabled && !hasText(document)) return { ok: false, error: "help_text_required" };
  const legal = document.role && document.role !== "none";
  if (legal && requested) return { ok: false, error: "invalid_document" };
  const help = legal ? null : requested && placementOf(shop.help, requested);
  const current = shop.help.articles.find((item) => item.slug === previous);
  if (previous) shop.documents.delete(previous);
  if (previous && slug !== previous) moveAnswers(previous, slug);
  shop.documents.set(slug, { ...document, slug });
  if (help && current?.topic === help.topic) Object.assign(current, help, { slug });
  else if (help !== undefined) {
    shop.help.articles = shop.help.articles.filter((item) => item !== current);
    if (help) shop.help.articles.push({ ...help, slug });
  } else if (current) current.slug = slug;
  store(shop);
  return { ok: true, ...adminDocument(shop, shop.documents.get(slug) ?? {}) };
}

const hasText = (document: DemoRecord | undefined): document is DemoRecord =>
  Boolean(document && String(document.markdown || "").trim());

function publicHelp({ documents, help }: Shop): DemoRecord {
  const articles = help.articles.flatMap(({ slug, topic, action, link, enabled }) => {
    const document = documents.get(slug);
    if (!enabled || !hasText(document)) return [];
    const text = String(document.markdown)
      .replace(/^\s*(?:#+|>|[-*+]|\d+[.)])\s+/gm, "")
      .replace(/\s+/g, " ");
    return [{ slug, title: document.title, topic, action, link: link ?? null, text }];
  });
  return {
    ok: true,
    topics: help.topics.filter((topic) => articles.some((article) => article.topic === topic.id)),
    articles,
  };
}

/** The article a new ticket was opened from; its writer is counted. */
export function demoTicketArticle(slug: unknown, language: string): DemoRecord | null {
  const document = shopNow(language).documents.get(String(slug || ""));
  if (!document) return null;
  countAnswer(String(document.slug), "wrote");
  return { slug: document.slug, title: document.title };
}

export function documentsDemoResponse(
  path: string,
  options: RequestInit,
  language: string
): DemoRecord | undefined {
  if (!/^\/(?:admin\/)?(?:documents|help)(?:\/|$)|^\/support\/help(?:\/helped)?$/.test(path))
    return undefined;
  const method = String(options.method || "GET").toUpperCase();
  const shop = shopNow(language);
  const body = jsonBody(options) as DemoRecord;

  if (path === "/support/help") return publicHelp(shop);
  if (path === "/support/help/helped") {
    const shown = shop.help.articles.some(({ slug, enabled }) => slug === body.slug && enabled);
    if (!shown) return { ok: false, error: "not_found" };
    countAnswer(String(body.slug), "helped");
    return { ok: true };
  }
  if (path === "/documents") {
    return {
      ok: true,
      documents: [...shop.documents.values()]
        .filter(hasText)
        .map(({ markdown: _markdown, ...document }) => document),
    };
  }
  if (path === "/admin/documents") {
    return method === "POST" ? saveDocument(shop, body) : adminList(shop);
  }
  if (path === "/admin/help" && method === "PUT") {
    if (body.revision !== helpRevision(shop.help)) return { ok: false, error: "help_changed" };
    const topics = body.topics as Schemas["AdminHelpLayoutBody"]["topics"];
    const known = new Map(shop.help.articles.map((item) => [item.slug, item]));
    const placed = topics.flatMap((topic) => topic.articles ?? []);
    if (placed.length !== known.size || placed.some((slug) => !known.has(slug)))
      return { ok: false, error: "help_changed" };
    shop.help = {
      topics: topics.map(({ id, title, icon }) => ({ id, title, icon })),
      articles: topics.flatMap(({ id, articles = [] }) =>
        articles.flatMap((slug) => {
          const article = known.get(slug);
          return article ? [{ ...article, topic: id }] : [];
        })
      ),
    };
    store(shop);
    return adminList(shop);
  }
  if (path === "/admin/help/articles" && method === "PUT") {
    const article = shop.help.articles.find((item) => item.slug === body.slug);
    if (!article) return { ok: false, error: "document_not_found" };
    if (body.enabled === true && !hasText(shop.documents.get(article.slug)))
      return { ok: false, error: "help_text_required" };
    article.enabled = body.enabled === true;
    store(shop);
    return { ok: true, slug: article.slug, enabled: article.enabled };
  }
  if (path === "/admin/help/starters" && method === "POST") {
    const added = addStarters(shop, String(body.language || language), false);
    store(shop);
    return { ...adminList(shop), added };
  }

  const [, admin, address] = path.match(/^\/(admin\/)?documents\/(.+)$/) ?? [];
  const slug = decodeURIComponent(address || "");
  const document = shop.documents.get(slug);
  if (!admin) return hasText(document) ? { ok: true, ...document } : notFound();
  if (method === "PUT") return saveDocument(shop, body, slug);
  if (method === "DELETE") {
    shop.documents.delete(slug);
    shop.help.articles = shop.help.articles.filter((item) => item.slug !== slug);
    moveAnswers(slug);
    store(shop);
    return { ok: true };
  }
  return document ? { ok: true, ...adminDocument(shop, document) } : notFound();
}

const notFound = (): DemoRecord => ({ ok: false, error: "document_not_found" });
