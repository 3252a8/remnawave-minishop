/**
 * «Settings» of the demo in another state, by the address (`?settings_demo=…`), for
 * screenshots and checks of its views: the ways to sign in, the plan, the shop's buttons;
 * `?settings_partner=off` — outside the partner programme.
 */
import type { DemoRecord } from "./dataset";

const NO_EMAIL = {
  email: null,
  email_verified: false,
  email_addresses: [],
  notification_email: null,
};
const NO_PLAN = {
  active: false,
  status: "EXPIRED",
  end_date: null,
  end_date_text: "",
  days_left: 0,
  auto_renew_enabled: false,
  auto_renew_available: false,
};
const ALL_WAYS = ["telegram", "email", "google", "passkey", "qr"];
const button = (id: string, icon: string, label: string) => ({
  id,
  icon,
  label,
  kind: "url",
  target: "https://example.com",
});
const BUTTONS = [
  button("channel", "Send", "Наш канал"),
  button("guides", "FileText", "Инструкции"),
  button("reviews", "Star", "Отзывы"),
];

type State = { user?: DemoRecord; settings?: DemoRecord; subscription?: DemoRecord };

const STATES: Record<string, State> = {
  // Every way the shop may offer, two of them linked, and the buttons of the shop.
  ways: { settings: { auth_providers: ALL_WAYS, menu_buttons: BUTTONS } },
  // Telegram alone, no plan.
  bare: {
    user: NO_EMAIL,
    settings: { auth_providers: ["telegram", "email", "google", "passkey"] },
    subscription: NO_PLAN,
  },
  // The email alone.
  email: {
    user: {
      telegram_linked: false,
      telegram_id: null,
      username: null,
      first_name: null,
      telegram_photo_url: "",
    },
    settings: { auth_providers: ["telegram", "email", "google"], menu_buttons: [BUTTONS[0]] },
    subscription: { auto_renew_enabled: false, auto_renew_available: true },
  },
  // The shop signs in by Telegram only and leaves no choice of notifications.
  telegram: {
    user: NO_EMAIL,
    settings: {
      auth_providers: ["telegram"],
      email_auth_enabled: false,
      notification_preferences_enabled: false,
    },
  },
  // Everything linked, and long words everywhere.
  long: {
    user: {
      username: "konstantin_konstantinopolsky",
      email: "konstantin.konstantinopolsky@very-long-domain.example",
      notification_email: "letters@very-long-domain.example",
      external_identities: [{ provider: "google", email: "k@example.com", can_unlink: true }],
      passkeys: [{ credential_id: "demo", name: "iPhone" }],
    },
    settings: {
      auth_providers: ALL_WAYS,
      menu_buttons: [
        button("tv", "Monitor", "Инструкции для телевизора и роутера"),
        button("chat", "MessageSquare", "Чат"),
      ],
    },
    subscription: { tariff_name: "Семейный безлимитный для всей семьи" },
  },
};

const demoState = () => new URLSearchParams(window.location.search).get("settings_demo") || "";

/** The account data of the demo in the state of the address; the same without one. */
export function settingsDemo<T extends DemoRecord>(data: T): T {
  const state = STATES[demoState()];
  if (!state) return data;
  const partner =
    new URLSearchParams(window.location.search).get("settings_partner") === "off"
      ? { partner_program_enabled: false }
      : {};
  const merged = (name: keyof State) => ({
    ...((data[name] as DemoRecord) || {}),
    ...(state[name] || {}),
  });
  return {
    ...data,
    user: merged("user"),
    settings: { ...merged("settings"), ...partner },
    subscription: merged("subscription"),
  };
}

/** The server refuses to save the notifications (`?settings_save=failed`). */
export const settingsSaveFails = () =>
  new URLSearchParams(window.location.search).get("settings_save") === "failed";
