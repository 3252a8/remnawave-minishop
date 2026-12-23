import { describe, expect, it } from "vitest";
import { documentSlug } from "./documentSlug";
import {
  applyLayout,
  helpGroups,
  helpRows,
  helpTopicId,
  isPlainDocument,
  layoutOf,
  moveRow,
  nearestRow,
  nextRow,
  topicTitleTaken,
  type HelpDocument,
  type HelpGroup,
} from "./helpLayout";

const topics = ["a", "b", "c"].map((id) => ({ id, title: id.toUpperCase(), icon: "Plug" }));
const doc = (slug: string, topic: string | null, position = 0): HelpDocument => ({
  slug,
  title: slug,
  markdown: "x",
  role: "none",
  show_in_settings: false,
  show_in_sidebar: false,
  group_title: null,
  sort_order: 0,
  help: topic ? { topic, position, action: "none", enabled: true } : null,
});
const documents = [doc("b1", "b", 2), doc("a2", "a", 1), doc("a1", "a", 0), doc("terms", null)];
const groups = helpGroups(topics, documents);
const shape = (value: HelpGroup[]) =>
  layoutOf(value).map(({ id, articles = [] }) => `${id}:${articles.join(",")}`);

describe("help layout", () => {
  // Rows: A, a1, a2, B, b1, C
  const rows = helpRows(groups);

  it("puts articles under their topics in the stored order", () => {
    expect(shape(groups)).toEqual(["a:a1,a2", "b:b1", "c:"]);
    expect(rows.map((row) => row.key)).toEqual([
      "topic:a",
      "article:a1",
      "article:a2",
      "topic:b",
      "article:b1",
      "topic:c",
    ]);
  });

  it("moves an article within its topic, to another one and into an empty one", () => {
    expect(shape(moveRow(groups, 1, 2))).toEqual(["a:a2,a1", "b:b1", "c:"]);
    expect(shape(moveRow(groups, 2, 3))).toEqual(["a:a1", "b:a2,b1", "c:"]);
    expect(shape(moveRow(groups, 4, 5))).toEqual(["a:a1,a2", "b:", "c:b1"]);
    expect(nearestRow(rows, 2, 0)).toBe(1);
  });

  it("walks an article through the topics with the arrows and stops at the edges", () => {
    expect(nextRow(rows, 1, -1)).toBeNull();
    expect(shape(moveRow(groups, 2, nextRow(rows, 2, 1)!))).toEqual(["a:a1", "b:a2,b1", "c:"]);
    expect(shape(moveRow(groups, 4, nextRow(rows, 4, -1)!))).toEqual(["a:a1,a2,b1", "b:", "c:"]);
    const last = moveRow(groups, 4, 5);
    expect(nextRow(helpRows(last), 5, 1)).toBeNull();
  });

  it("moves a topic together with its articles", () => {
    expect(nextRow(rows, 0, -1)).toBeNull();
    expect(shape(moveRow(groups, 0, nextRow(rows, 0, 1)!))).toEqual(["b:b1", "a:a1,a2", "c:"]);
    expect(shape(moveRow(groups, 5, nextRow(rows, 5, -1)!))).toEqual(["a:a1,a2", "c:", "b:b1"]);
    expect(nearestRow(rows, 0, 3)).toBe(4);
    expect(nearestRow(rows, 5, 1)).toBe(0);
    expect(moveRow(groups, 0, 0)).toBe(groups);
  });

  it("shows a new order before the server answers", () => {
    const next = applyLayout(moveRow(groups, 4, 5), documents);
    expect(shape(helpGroups(next.topics, next.documents))).toEqual(["a:a1,a2", "b:", "c:b1"]);
    expect(next.documents.find((item) => item.slug === "terms")?.help).toBeNull();
  });

  it("keeps legal and navigation pages among the documents", () => {
    expect(isPlainDocument(doc("terms", null))).toBe(true);
    expect(isPlainDocument(doc("a1", "a"))).toBe(false);
    expect(isPlainDocument({ ...doc("a1", "a"), role: "privacy_policy" })).toBe(true);
    expect(isPlainDocument({ ...doc("a1", "a"), show_in_settings: true })).toBe(true);
  });

  it("names topics and addresses in Latin", () => {
    expect(documentSlug("VPN включён, но сайты не открываются")).toBe(
      "vpn-vklyuchen-no-sayty-ne-otkryvayutsya"
    );
    expect(documentSlug("  Объезд / Щука — Café ")).toBe("obezd/schuka-cafe");
    expect(helpTopicId("Подключение", topics)).toBe("podklyuchenie");
    expect(helpTopicId("A", topics)).toBe("a-2");
    expect(helpTopicId("???", topics)).toBe("topic");
    expect(topicTitleTaken(" a ", topics)).toBe(true);
    expect(topicTitleTaken("a", topics, "a")).toBe(false);
  });
});
