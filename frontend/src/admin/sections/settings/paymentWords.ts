import {
  Bitcoin,
  CreditCard,
  Globe2,
  Plug,
  Receipt,
  Repeat2,
  Smartphone,
  WalletCards,
} from "$components/ui/icons.js";
import { buttonStep, type PaymentButton, type PaymentProvider } from "$lib/admin/settingsPayments";
import type { PaymentMethodOrderItem } from "$lib/admin/paymentMethodsOrder";
import type { AdminSettingField } from "$lib/admin/settingsSections";
import type { SettingsFieldTools } from "$lib/admin/settingsFieldTools.svelte";
import type { BuilderRailIcon } from "../../builder/railIcon";
import type { Translate } from "$lib/webapp/types";

const ICONS: Record<string, BuilderRailIcon> = {
  connection: Plug,
  accounting: Receipt,
  sbp: Smartphone,
  crypto: Bitcoin,
  international: Globe2,
  "all-methods": WalletCards,
  subscription: Repeat2,
  "subscription-card": Repeat2,
  "subscription-sbp": Repeat2,
};
export const stepIcon = (step: string): BuilderRailIcon => ICONS[step] || CreditCard;

/** The step's name: a payment system of a new kind of button shows the button's own id. */
export function stepName(at: Translate, step: string): string {
  return at(`settings_payment_step_${step.replace(/-/g, "_")}`, {}, step);
}

/** Where a customer meets a button: each place has a text of its own. */
export type PaymentPlace = "webapp" | "telegram";

/** The texts of a button of the shop's order, by its id there: `platega_sbp`. */
export function orderedButtonWords(
  tools: SettingsFieldTools,
  id: string
): Pick<PaymentButton, "labels"> {
  const text = (part: string) => tools.field(`PAYMENT_${id.toUpperCase()}_${part}`) || undefined;
  return {
    labels: {
      "webapp-ru": text("WEBAPP_LABEL_RU"),
      "webapp-en": text("WEBAPP_LABEL_EN"),
      "telegram-ru": text("TELEGRAM_LABEL_RU"),
      "telegram-en": text("TELEGRAM_LABEL_EN"),
    },
  };
}

/** What the customer reads on a button now, with the unsaved words. */
export function buttonLabel(
  tools: SettingsFieldTools,
  button: Pick<PaymentButton, "labels">,
  place: PaymentPlace,
  language: string,
  fallback: string
): string {
  const code = language.toLowerCase().startsWith("en") ? "en" : "ru";
  const field = button.labels[`${place}-${code}`];
  // The manifest's default is in the payment system's language; the server's own label
  // (`fallback`) is what an empty field shows to a customer.
  const own = field ? String(tools.value(field) || "").trim() : "";
  if (own) return own;
  return place === "telegram" ? buttonLabel(tools, button, "webapp", language, fallback) : fallback;
}

/** The words of the button an icon setting (`PAYMENT_<ID>_WEBAPP_ICON`) belongs to. */
export function paymentIconButton(
  tools: SettingsFieldTools,
  icon: AdminSettingField,
  language: string
): string {
  const code = language.toLowerCase().startsWith("en") ? "EN" : "RU";
  const words = tools.field(icon.key.replace(/_ICON$/, `_LABEL_${code}`));
  const own = words ? String(tools.value(words) || "").trim() : "";
  const id = /^PAYMENT_(.+)_WEBAPP_ICON$/.exec(icon.key)?.[1]?.toLowerCase();
  const options = tools.field("PAYMENT_METHODS_ORDER")?.payment_method_options;
  return own || options?.find((option) => option.id.toLowerCase() === id)?.label || "";
}

export type ShownPayment = {
  id: string;
  label: string;
  telegramLabel: string;
  emoji: string;
  /** The icon chosen for the button in the panel. */
  icon: string;
  logo: string;
  step?: string;
};

/** The buttons a customer sees, in the shop's order, with every unsaved change. */
export function shownPayments(
  tools: SettingsFieldTools,
  items: readonly PaymentMethodOrderItem[],
  providers: readonly PaymentProvider[],
  shown: (provider: PaymentProvider, button: PaymentButton) => boolean,
  language: string
): ShownPayment[] {
  const buttons = new Map(
    providers.flatMap((provider) =>
      provider.buttons.map((button) => [button.id.toLowerCase(), { provider, button }] as const)
    )
  );
  const result: ShownPayment[] = [];
  const add = (id: string, label: string): void => {
    const own = buttons.get(id)!;
    const { provider, button } = own;
    buttons.delete(id);
    if (!shown(provider, button)) return;
    const { emoji, icon } = button.labels;
    const logo = [button.adminOnly, provider.toggle, ...provider.connection].find(
      (field) => field?.provider_logo_url
    )?.provider_logo_url;
    result.push({
      id,
      label: buttonLabel(tools, button, "webapp", language, label),
      telegramLabel: buttonLabel(tools, button, "telegram", language, label),
      emoji: emoji ? String(tools.value(emoji) || emoji.default || "") : "",
      icon: icon ? String(tools.value(icon) || icon.placeholder || "") : "",
      logo: logo || "",
      step: buttonStep(provider, button),
    });
  };
  for (const item of items) {
    if (buttons.has(item.id)) add(item.id, item.label);
    else if (item.known && item.enabled && !item.admin_only)
      result.push({
        id: item.id,
        label: item.label,
        telegramLabel: item.label,
        emoji: "",
        icon: "",
        logo: "",
      });
  }
  // A button the saved order does not name yet: the shop adds it at the end.
  for (const [id, { provider }] of [...buttons]) add(id, provider.id);
  return result;
}
