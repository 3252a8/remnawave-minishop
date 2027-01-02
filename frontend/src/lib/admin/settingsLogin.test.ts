import { describe, expect, it } from "vitest";
import { loginPreview, missingLogin, offeredLogins } from "./settingsLogin";

const tools = (values: Record<string, unknown>) => ({
  effective: (key: string) => values[key] ?? "",
  configured: (key: string) => Boolean(values[key]),
});
const SMTP = {
  SMTP_HOST: "smtp.example.com",
  SMTP_PORT: 587,
  SMTP_USERNAME: "shop",
  SMTP_PASSWORD: "set",
  SMTP_FROM_EMAIL: "shop@example.com",
};
const oidc = (name: string) => ({
  [`${name}_OIDC_ENABLED`]: true,
  [`${name}_OIDC_CLIENT_ID`]: "id",
  [`${name}_OIDC_CLIENT_SECRET`]: "set",
});

describe("the ways to sign in the server offers", () => {
  it("come in the server's order", () => {
    const all = tools({
      QR_LOGIN_ENABLED: true,
      PASSKEY_LOGIN_ENABLED: true,
      ...oidc("DISCORD"),
      ...oidc("YANDEX"),
      ...oidc("GOOGLE"),
      EMAIL_LOGIN_ENABLED: true,
      ...SMTP,
      TELEGRAM_LOGIN_ENABLED: true,
    });
    expect(offeredLogins(all)).toEqual([
      "telegram",
      "email",
      "google",
      "yandex",
      "discord",
      "passkey",
      "qr",
    ]);
  });

  it("leave out a method that has not all it needs", () => {
    expect(offeredLogins(tools({ ...oidc("GOOGLE"), GOOGLE_OIDC_CLIENT_SECRET: "" }))).toEqual([]);
    const email = { EMAIL_LOGIN_ENABLED: true, ...SMTP };
    expect(offeredLogins(tools(email))).toEqual(["email"]);
    expect(offeredLogins(tools({ ...email, SMTP_PASSWORD: "" }))).toEqual([]);
    expect(offeredLogins(tools({ EMAIL_LOGIN_ENABLED: true, QA_AUTH_ENABLED: true }))).toEqual([
      "email",
    ]);
  });
});

describe("a method that is not on the sign-in screen", () => {
  const status = (values: Record<string, unknown>, inactive = false) =>
    missingLogin(
      { id: "google", toggle: { key: "GOOGLE_OIDC_ENABLED", label: "", type: "bool", inactive } },
      { ...tools(values), value: ({ key }) => values[key] }
    );

  it("says why, and one that is there says nothing", () => {
    expect(status({})).toBe("disabled");
    expect(status({ GOOGLE_OIDC_ENABLED: true })).toBe("settings_login_not_ready");
    expect(status(oidc("GOOGLE"), true)).toBe("settings_login_server_off");
    expect(status(oidc("GOOGLE"))).toBeUndefined();
  });
});

describe("the preview of the sign-in screen", () => {
  it("carries the look and the rules of the page's settings", () => {
    expect(
      loginPreview(
        tools({
          WEBAPP_TITLE: "Shop",
          TELEGRAM_LOGIN_ENABLED: true,
          TELEGRAM_OAUTH_CLIENT_ID: "42",
          EMAIL_LOGIN_ENABLED: true,
          ...SMTP,
          EMAIL_LOGIN_WIDE_BUTTON: true,
          WEBAPP_COMPACT_LOGIN_ENABLED: true,
          REGISTRATION_INVITE_ONLY_ENABLED: true,
          MAINTENANCE_MODE_AUTO_ENABLED: true,
          WEBAPP_PRIMARY_COLOR: "#ff3366",
        })
      )
    ).toEqual({
      title: "Shop",
      authProviders: ["telegram", "email"],
      emailAuthEnabled: true,
      compactLoginEnabled: true,
      wideAuthProviders: ["email"],
      registrationInviteOnlyEnabled: true,
      maintenanceModeEnabled: false,
      maintenanceAutoEnabled: true,
      primaryColor: "#ff3366",
      telegramOAuthClientId: 42,
    });
  });
});
