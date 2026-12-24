import type { Translate } from "../webapp/types";
import type { HelpAction, HelpDocument } from "./helpLayout";
import { normalizeMessageButtonLink } from "./messageButtonTargets";

// The words customers read on these buttons, a shop's own translations included. The
// renewal button says "pay" to a customer whose subscription has ended.
const CUSTOMER_LABELS: Partial<Record<HelpAction, string>> = {
  install: "wa_install_and_configure",
  renew: "wa_renew_subscription",
  traffic: "wa_add_traffic",
  devices: "wa_devices_title",
  payments: "wa_payment_history_title",
};

/** The button under an article as customers see it; empty when there is none. */
export function helpButtonLabel(t: Translate, action: HelpAction, linkLabel = ""): string {
  const key = CUSTOMER_LABELS[action];
  return key ? t(key) : action === "link" ? linkLabel.trim() : "";
}

export function articleButtonLabel(t: Translate, article: HelpDocument): string {
  return helpButtonLabel(t, article.help?.action ?? "none", article.help?.link?.label);
}

/** The address of the owner's own button, or null when customers must not open it. */
export function helpButtonLink(value: string): string | null {
  const raw = value.trim();
  if (/^tg:\/\/[a-z][a-z0-9_-]*\/?(?:[?#]\S*)?$/i.test(raw) && raw.length <= 2048)
    return raw.replace(/^tg/i, "tg");
  const link = normalizeMessageButtonLink(raw);
  return link?.startsWith("https://") ? link : null;
}
