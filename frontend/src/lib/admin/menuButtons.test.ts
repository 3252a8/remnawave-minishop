import { describe, expect, it } from "vitest";

import {
  cabinetMenuButtons,
  createMenuButtonDraft,
  parseMenuButtonDrafts,
  reorderMenuButtonDrafts,
  serializeMenuButtonDrafts,
} from "./menuButtons.js";

describe("menu button drafts", () => {
  it("round-trips localized menu buttons", () => {
    const button = createMenuButtonDraft(["ru", "en"]);
    button.labels = { ru: "Помощь", en: "Help" };
    button.kind = "telegram";
    button.target = "https://t.me/help";

    expect(button.webapp_icon).toBe("ExternalLink");
    expect(button.telegram_emoji).toBe("🔗");
    expect(button.show_in_bot).toBe(true);
    expect(button.show_in_telegram_webapp).toBe(true);
    expect(button.show_in_browser).toBe(true);

    expect(parseMenuButtonDrafts(serializeMenuButtonDrafts([button]))).toEqual({
      buttons: [button],
      invalid: false,
    });
  });

  it("reports malformed persisted JSON", () => {
    expect(parseMenuButtonDrafts("{oops")).toEqual({ buttons: [], invalid: true });
  });

  it("round-trips optional install destinations without requiring them on old drafts", () => {
    const button = {
      ...createMenuButtonDraft(["en"]),
      kind: "webapp" as const,
      target: "install",
      platform: "ios",
      app: "client-v2",
    };
    expect(parseMenuButtonDrafts(serializeMenuButtonDrafts([button])).buttons).toEqual([button]);
  });

  it("defaults legacy buttons to both menus and preserves explicit visibility", () => {
    const parsed = parseMenuButtonDrafts(
      JSON.stringify([
        {
          id: "legacy",
          kind: "external",
          target: "https://example.com",
          icon: "Send",
          labels: { en: "Legacy" },
          show_in_webapp: false,
        },
      ])
    );

    expect(parsed.buttons[0]).toMatchObject({
      webapp_icon: "Send",
      telegram_emoji: "✈️",
      show_in_bot: true,
      show_in_telegram_webapp: false,
      show_in_browser: false,
    });
  });

  it("migrates a legacy emoji to separate Web App and Telegram values", () => {
    const parsed = parseMenuButtonDrafts(
      JSON.stringify([
        {
          id: "legacy_emoji",
          kind: "external",
          target: "https://example.com",
          icon: "📢",
          labels: { en: "News" },
        },
      ])
    );

    expect(parsed.buttons[0]).toMatchObject({
      webapp_icon: "Megaphone",
      telegram_emoji: "📢",
    });
  });

  it("reorders buttons without mutating the source", () => {
    const first = createMenuButtonDraft(["en"]);
    const second = createMenuButtonDraft(["en"]);
    const source = [first, second];

    expect(reorderMenuButtonDrafts(source, 0, 1)).toEqual([second, first]);
    expect(source).toEqual([first, second]);
  });

  it("preserves an information page target for backend validation", () => {
    const button = createMenuButtonDraft(["en"]);
    button.kind = "page";
    button.target = "/company/about";
    button.labels = { en: "About" };

    expect(parseMenuButtonDrafts(serializeMenuButtonDrafts([button]))).toEqual({
      buttons: [button],
      invalid: false,
    });
  });
});

describe("the cabinet's own buttons", () => {
  const draft = (id: string, more: Record<string, unknown> = {}) => ({
    ...createMenuButtonDraft(["ru", "en"]),
    id,
    target: "https://example.com",
    labels: { ru: `${id} по-русски`, en: id },
    ...more,
  });
  const shown = (buttons: unknown[], place: "telegram" | "browser", language = "en") =>
    cabinetMenuButtons(JSON.stringify(buttons), place, language, "ru");

  it("stand where their marks say", () => {
    const buttons = [
      draft("everywhere"),
      draft("mini", { show_in_browser: false }),
      draft("site", { show_in_telegram_webapp: false }),
      draft("bot_only", { show_in_browser: false, show_in_telegram_webapp: false }),
    ];
    expect(shown(buttons, "telegram").map(({ id }) => id)).toEqual(["everywhere", "mini"]);
    expect(shown(buttons, "browser").map(({ id }) => id)).toEqual(["everywhere", "site"]);
  });

  it("leave out a button that is not ready", () => {
    const buttons = [
      draft("no_target", { target: " " }),
      draft("no_words", { labels: { ru: "", en: " " } }),
      draft("no_scheme", { target: "example.com/news" }),
      draft("no_path", { kind: "page", target: "help" }),
      draft("ready"),
    ];
    expect(shown(buttons, "browser").map(({ id }) => id)).toEqual(["ready"]);
    expect(cabinetMenuButtons("{oops", "browser", "ru", "ru")).toEqual([]);
  });

  it("speak the customer's language, then the shop's, then any", () => {
    const words = (labels: Record<string, string>, language: string) =>
      shown([draft("words", { labels })], "browser", language)[0]?.label;
    expect(words({ ru: "Новости", en: "News" }, "en-US")).toBe("News");
    expect(words({ ru: "Новости", de: "Neues" }, "en")).toBe("Новости");
    expect(words({ de: "Neues" }, "en")).toBe("Neues");
  });
});
