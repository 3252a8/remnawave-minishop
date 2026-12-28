/** What the views of «Account» are given (SettingsAccount.svelte makes it once for them). */
import type { NotificationPreferences } from "$lib/webapp/notificationPreferences.js";
import type { Translate, VoidAction } from "$lib/webapp/types.js";
import type { ChannelId, LoginAdvice, LoginWay, PlanFact } from "./settingsState";

export type NamedWay = LoginWay & { name: string };

export type AccountFacts = {
  ways: readonly NamedWay[];
  /** «2 ways to sign in». */
  waysText: string;
  advice: LoginAdvice;
  /** The advice in words: a line under the ways, or short beside a title. */
  adviceText: string;
  adviceShort: string;
  /** Something on «Security» waits for the customer, as the core's own row says. */
  attention: boolean;
  /** Null when the shop leaves the customer no choice of notifications. */
  preferences: NotificationPreferences | null;
  /** The channels notifications may come by. */
  channels: readonly ChannelId[];
  plan: PlanFact;
  /** The profile beside says the plan and its end already. */
  planSaid: boolean;
};

export type AccountActions = {
  payments: VoidAction;
  security: VoidAction;
  notifications: VoidAction;
  /** Null without a sign-in by a QR code. */
  scan: VoidAction | null;
  link: (way: string) => void;
};

export type AccountView = { facts: AccountFacts; go: AccountActions; t: Translate };
