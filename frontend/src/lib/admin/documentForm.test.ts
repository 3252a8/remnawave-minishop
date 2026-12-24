import { describe, expect, it } from "vitest";
import { documentDraft, documentForm, documentFormErrors, freeSlug } from "./documentForm";
import { helpButtonLabel, helpButtonLink } from "./helpButton";
import type { HelpDocument } from "./helpLayout";

const topics = [
  { id: "connect", title: "Connecting", icon: "Plug" },
  { id: "payment", title: "Payment", icon: "CreditCard" },
];
const saved: HelpDocument = {
  title: "Channel",
  slug: "channel",
  markdown: "Read us",
  role: "none",
  show_in_settings: true,
  show_in_sidebar: false,
  group_title: "News",
  sort_order: 5,
  help: {
    topic: "payment",
    action: "link",
    link: { label: "Open", url: "https://t.me/shop" },
    enabled: false,
    position: 0,
    helped: 0,
    wrote: 0,
  },
};
const article = (values: object = {}) => ({
  ...documentForm(null, topics),
  title: "Why?",
  slug: "why",
  markdown: "Because",
  ...values,
});

describe("document form", () => {
  it("starts a new article shown, in the topic it was opened from", () => {
    expect(documentForm(null, topics)).toMatchObject({ topic: "connect", shown: true });
    expect(documentForm(null, topics, "payment").topic).toBe("payment");
    expect(documentForm(null, []).topic).toBe("");
  });

  it("saves an unchanged document as it was", () => {
    const { help, ...rest } = saved;
    expect(documentDraft(documentForm(saved, topics), "article", topics, "article")).toEqual({
      ...rest,
      help: { topic: help?.topic, action: "link", link: help?.link, enabled: false },
    });
  });

  it("takes a page out of the help as a document and keeps the rest of it", () => {
    const draft = documentDraft(documentForm(saved, topics), "document", topics, "article");
    expect(draft).toMatchObject({ slug: "channel", group_title: "News", help: null });
  });

  it("says nothing about the help for a page that is and stays a document", () => {
    // Somebody else may have moved it to the help since this list was loaded.
    const form = documentForm({ ...saved, help: null }, topics);
    expect(documentDraft(form, "document", topics, "document")).not.toHaveProperty("help");
    expect(documentDraft(article(), "document", topics, null)).not.toHaveProperty("help");
  });

  it("creates the topic named in the form together with the article", () => {
    const form = article({ topic: "", newTopic: " Routers ", newTopicIcon: "Router" });
    expect(documentDraft(form, "article", topics, null).help).toMatchObject({
      topic: "routers",
      new_topic: { title: "Routers", icon: "Router" },
    });
    expect(documentDraft(article(), "article", topics, null).help).not.toHaveProperty("new_topic");
  });

  it("names what is missing at its field", () => {
    const errors = (values: object, kind: "article" | "document" = "article") =>
      documentFormErrors(article(values), kind, topics, ["taken"]);
    expect(errors({})).toEqual({});
    expect(errors({ title: " ", slug: "" })).toEqual({ title: "help_title_required" });
    expect(errors({ markdown: " \n" })).toEqual({ markdown: "help_text_required" });
    expect(errors({ markdown: "", shown: false })).toEqual({});
    expect(errors({ markdown: "" }, "document")).toEqual({});
    expect(errors({ slug: "Bad address" })).toEqual({ slug: "documents_address_invalid" });
    expect(errors({ slug: "/taken" })).toEqual({ slug: "documents_address_taken" });
    expect(errors({ topic: "", newTopic: "payment" })).toEqual({ topic: "help_topic_name_taken" });
    expect(errors({ action: "link", linkUrl: "javascript:alert(1)" })).toEqual({
      linkLabel: "help_link_label_required",
      linkUrl: "help_link_url_invalid",
    });
  });

  it("makes a free address of the title", () => {
    expect(freeSlug("How to pay", "article", ["how-to-pay", "how-to-pay-2"])).toBe("how-to-pay-3");
    expect(freeSlug("\u5982\u4f55", "article", [])).toBe("article");
    expect(freeSlug("\u5982\u4f55", "document", ["page"])).toBe("page-2");
    expect(freeSlug("  ", "article", [])).toBe("");
  });

  it("keeps long generated addresses valid even when they need a suffix", () => {
    const title = Array(5).fill("\u0449".repeat(30)).join("/");
    const first = freeSlug(title, "article", []);
    const second = freeSlug(title, "article", [first]);
    expect(second).toMatch(/-2$/);
    for (const slug of [first, second]) {
      expect(documentFormErrors(article({ slug }), "article", topics, [])).toEqual({});
    }
  });
});

describe("the button of an article", () => {
  it("opens only https and Telegram addresses", () => {
    expect(helpButtonLink(" https://example.test/a?b=1 ")).toBe("https://example.test/a?b=1");
    expect(helpButtonLink("@our_shop")).toBe("https://t.me/our_shop");
    expect(helpButtonLink("TG://resolve?domain=shop")).toBe("tg://resolve?domain=shop");
    for (const bad of ["", "http://example.test", "javascript:alert(1)", "tg://", "/support"])
      expect(helpButtonLink(bad)).toBeNull();
  });

  it("is named with the customer's own words", () => {
    const t = (key: string) => `[${key}]`;
    expect(helpButtonLabel(t, "traffic")).toBe("[wa_add_traffic]");
    expect(helpButtonLabel(t, "link", " Channel ")).toBe("Channel");
    expect(helpButtonLabel(t, "none")).toBe("");
  });
});
