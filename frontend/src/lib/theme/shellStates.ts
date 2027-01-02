/**
 * The state of the customer and the screen on the shell:
 * attributes the core sets on `.app-shell` and on `<html>` so that a theme can style by
 * them without reading the page's text. Windows and sheets are drawn outside the shell,
 * hence `<html>` too. Part of the theme contract (`theme-contract.json`, `shell_states`).
 */

export type ShellStateSpec = {
  attribute: string;
  summary: string;
  values: Readonly<Record<string, string>>;
};

/** How long before its end a subscription is «ending soon», as the home screen says it. */
export const SUBSCRIPTION_EXPIRING_MS = 24 * 60 * 60 * 1000;
/** The share of the traffic limit from which the traffic is «low», as the top-up offer. */
export const TRAFFIC_LOW_SHARE = 0.8;

export const THEME_SHELL_STATES = {
  sub: {
    attribute: "data-sub",
    summary: "The customer's subscription.",
    values: {
      active: "Paid and running.",
      expiring: "Running, ends in less than 24 hours.",
      inactive: "Was there and has ended.",
      trial: "A trial is running.",
      none: "Never had one, or the visitor has not signed in.",
    },
  },
  traffic: {
    attribute: "data-traffic",
    summary: "The traffic of the subscription's limit.",
    values: {
      ok: "Below 80% of the limit, or no limit.",
      low: "80% of the limit or more.",
      depleted: "The limit is used up.",
    },
  },
  screen: {
    attribute: "data-screen",
    summary: "The screen of the cabinet that is open.",
    values: {
      home: "Home.",
      devices: "Devices.",
      family: "People who share the subscription.",
      invite: "Bonuses: friends, gifts and codes.",
      support: "Support.",
      settings: "Settings.",
      install: "Installation of the app.",
      notifications: "Notifications.",
      security: "Security of the account.",
      "payment-history": "Payment history.",
      partner: "The partner's cabinet.",
      status: "The state of the servers.",
      surveys: "Surveys.",
      trial: "The trial offer.",
      admin: "The admin panel.",
    },
  },
} as const satisfies Record<string, ShellStateSpec>;

export type ShellStateName = keyof typeof THEME_SHELL_STATES;
export const THEME_SHELL_STATE_NAMES = Object.keys(THEME_SHELL_STATES) as ShellStateName[];
export type SubscriptionState = keyof (typeof THEME_SHELL_STATES)["sub"]["values"];
export type TrafficState = keyof (typeof THEME_SHELL_STATES)["traffic"]["values"];
