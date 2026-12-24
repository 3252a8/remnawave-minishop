import { describe, expect, it, vi } from "vitest";
import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import {
  articleButton,
  articleCountLabel,
  searchHelp,
  startArticles,
  suggestHelp,
  supportHelpFromPayload,
  type SupportHelp,
} from "./supportHelp";

const article = (slug: string, topic: string, title: string, text = "") => ({
  slug,
  topic,
  title,
  text,
  action: "none",
});
const help: SupportHelp = supportHelpFromPayload({
  topics: [
    { id: "connect", title: "Connecting", icon: "Plug" },
    { id: "payment", title: "Payment", icon: "CreditCard" },
    { id: "empty", title: "Empty", icon: "X" },
  ],
  articles: [
    article("install", "connect", "How to install", "Refresh the payment page"),
    article("sites", "connect", "Счёт открыт, но сайты молчат", "Обновите подписку в приложении."),
    article("renew", "payment", "Как продлить подписку", "Выберите срок."),
    article("lost", "unknown", "Without a topic"),
  ],
});
const slugs = (list: { slug: string }[]) => list.map((item) => item.slug);

describe("support help", () => {
  it("drops empty topics and articles without a topic", () => {
    expect(help.topics.map((topic) => topic.id)).toEqual(["connect", "payment"]);
    expect(slugs(help.articles)).toEqual(["install", "sites", "renew"]);
    expect(supportHelpFromPayload(null)).toEqual({ topics: [], articles: [] });
    expect(supportHelpFromPayload({ topics: "x", articles: [null] }).articles).toEqual([]);
  });

  it("starts with the first article of every topic", () => {
    expect(slugs(startArticles(help))).toEqual(["install", "renew", "sites"]);
    expect(slugs(startArticles(help, 2))).toEqual(["install", "renew"]);
  });

  it("finds words by their beginning in titles and texts, without case and ё", () => {
    expect(slugs(searchHelp(help, "СЧЕТ"))).toEqual(["sites"]);
    expect(slugs(searchHelp(help, "сайт"))).toEqual(["sites"]);
    expect(slugs(searchHelp(help, "подписка"))).toEqual(["renew", "sites"]);
    expect(slugs(searchHelp(help, "  payments, page "))).toEqual(["install"]);
    // The middle of a word is not its beginning, and every word has to be there.
    expect(searchHelp(help, "писку")).toEqual([]);
    expect(searchHelp(help, "сайты срок")).toEqual([]);
    expect(searchHelp(help, " .,! ")).toEqual([]);
  });

  it("suggests articles for a sentence only when the title speaks about it", () => {
    expect(slugs(suggestHelp(help, "Не могу продлить подписку"))).toEqual(["renew"]);
    expect(slugs(suggestHelp(help, "продлить"))).toEqual(["renew"]);
    expect(suggestHelp(help, "Не могу выбрать цвет")).toEqual([]);
    expect(suggestHelp(help, "")).toEqual([]);
  });

  it("gives an article the button of its action or the owner's own link", () => {
    const run = vi.fn();
    const openLink = vi.fn();
    const button = (action: string, link: unknown = null) => {
      const [item] = supportHelpFromPayload({
        topics: [{ id: "a", title: "A" }],
        articles: [{ ...article("x", "a", "X"), action, link }],
      }).articles;
      return articleButton(item, { renew: { label: "Renew", run }, openLink });
    };
    expect(button("renew")?.label).toBe("Renew");
    expect(button("traffic")).toBeUndefined();
    expect(button("link")).toBeUndefined();
    expect(button("link", { label: "X", url: "javascript:alert(1)" })).toBeUndefined();
    const own = button("link", { label: "Channel", url: "tg://resolve?domain=shop" });
    expect(own?.label).toBe("Channel");
    own?.run();
    expect(openLink).toHaveBeenCalledWith("tg://resolve?domain=shop");
  });

  it.each([
    ["ru", ru, ["0 статей", "1 статья", "3 статьи", "11 статей", "21 статья", "22 статьи"]],
    ["en", en, ["0 articles", "1 article", "3 articles", "11 articles", "21 articles"]],
  ] as const)("counts articles in %s", (language, locale, expected) => {
    const t = (key: string, params: Record<string, unknown> = {}) =>
      (locale as Record<string, string>)[key].replace("{count}", String(params.count));
    expect(
      expected.map((text) => articleCountLabel(t, Number.parseInt(text, 10), language))
    ).toEqual(expected);
  });
});
