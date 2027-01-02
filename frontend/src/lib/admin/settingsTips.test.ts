import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { settingsTips } from "./settingsTips";

type Values = Record<string, unknown>;

const READY: Values = {
  MAINTENANCE_MODE_ENABLED: false,
  MAINTENANCE_MODE_AUTO_ENABLED: true,
  LOG_CHAT_ID: -100123,
  BACKUP_ENABLED: true,
  TELEGRAM_ANTIFLOOD_ENABLED: true,
  WEBAPP_TITLE: "Example",
  WEBAPP_LOGO_URL: "/logo.webp",
  SUPPORT_LINK: "@help",
  SUPPORT_TICKETS_ENABLED: false,
  SMTP_USERNAME: "user",
  SMTP_FROM_EMAIL: "shop@example.com",
  SUBSCRIPTION_NOTIFICATIONS_ENABLED: true,
  SUBSCRIPTION_GUIDES_ENABLED: true,
  REFERRAL_PROGRAM_ENABLED: true,
  SERVER_STATUS_ENABLED: true,
};

function tips(
  values: Values = {},
  { logins = 2, payments = 2, reported = [] as string[] } = {}
): string[] {
  const shop: Values = { ...READY, ...values };
  return settingsTips({
    tools: {
      effective: (key) => shop[key] ?? "",
      configured: (key) => Boolean(shop[key]),
      field: (key) => (key in shop ? { key, label: key } : undefined),
    },
    logins,
    payments,
    reported: new Set(reported),
  }).map((tip) => tip.id);
}

describe("the tips of the settings overview", () => {
  it("has nothing to say about a shop that is set up", () => {
    expect(tips()).toEqual([]);
  });

  it("starts with what keeps customers out, then the money and the data", () => {
    const shop = {
      MAINTENANCE_MODE_ENABLED: true,
      WEBAPP_LOGO_URL: "",
      BACKUP_ENABLED: false,
      LOG_CHAT_ID: "",
    };
    expect(tips(shop, { logins: 0 })).toEqual([
      "maintenance",
      "no_login",
      "log_chat",
      "backups",
      "logo",
    ]);
  });

  it("asks for a name while the shop has the one of the server", () => {
    expect(tips({ WEBAPP_TITLE: "/minishop" })).toEqual(["name"]);
  });

  it("asks for a contact only when the tickets are off too", () => {
    expect(tips({ SUPPORT_LINK: "" })).toEqual(["support"]);
    expect(tips({ SUPPORT_LINK: "", SUPPORT_TICKETS_ENABLED: true })).toEqual([]);
  });

  it("does not repeat what the server reports", () => {
    const noMail = { SMTP_USERNAME: "", SMTP_FROM_EMAIL: "" };
    expect(tips(noMail)).toEqual(["mail"]);
    expect(tips(noMail, { reported: ["smtp_incomplete"] })).toEqual([]);
    expect(tips({}, { payments: 0 })).toEqual([]);
    expect(tips({}, { payments: 1 })).toEqual(["spare_payment"]);
  });

  it("keeps quiet about a setting the server does not know", () => {
    const shop = settingsTips({
      tools: { effective: () => "", configured: () => false, field: () => undefined },
      logins: 1,
      payments: 2,
      reported: new Set(),
    });
    expect(shop).toEqual([]);
  });

  it.each(["ru", "en"])("has the words of every tip in %s", (language) => {
    const locale: Record<string, string> = JSON.parse(
      readFileSync(new URL(`../../../../locales/${language}.json`, import.meta.url), "utf8")
    );
    const everything = settingsTips({
      tools: {
        effective: (key) => key === "MAINTENANCE_MODE_ENABLED",
        configured: () => false,
        field: (key) => ({ key, label: key }),
      },
      logins: 0,
      payments: 1,
      reported: new Set(),
    });
    expect(everything).toHaveLength(15);
    const keys = everything.flatMap(({ id, weight }) => [
      ...(weight === "problem" ? [] : [`admin_settings_tip_${id}`]),
      `admin_settings_tip_${id}_hint`,
    ]);
    expect(keys.filter((key) => !locale[key])).toEqual([]);
  });
});
