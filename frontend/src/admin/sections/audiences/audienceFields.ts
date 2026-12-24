import type { TranslateFn } from "$components/patterns/admin/types";
import {
  directoryFilterOptions,
  panelFilterOptions,
  premiumFilterOptions,
} from "$lib/admin/directoryFilterOptions";
import { userSourceOptions } from "$lib/admin/userSources";
import { broadcastClients } from "$lib/webapp/deviceClient";

export type AudienceOption = { value: string; label: string };
export type AudienceField = {
  key: string;
  label: string;
  type?: "date";
  items?: AudienceOption[];
};
export type AudienceFieldGroup = { title: string; fields: AudienceField[] };
export type AudienceExtensionFilter = { id: string; label: string; options: AudienceOption[] };
export type AudienceCondition = { key: string; label: string; value: string };

const PLATFORMS = ["Android", "iOS", "iPadOS", "Windows", "Linux", "macOS", "tvOS"];

/** The editable audience conditions, grouped as the editor shows them. */
export function audienceFieldGroups(
  at: TranslateFn,
  tariffs: Record<string, string>
): AudienceFieldGroup[] {
  const any = { value: "all", label: at("filter_all") };
  const anyEmpty = { ...any, value: "" };
  return [
    {
      title: "audience_people",
      fields: [
        { key: "filter", label: "users_filters_title", items: directoryFilterOptions(at) },
        { key: "panel_status", label: "audience_panel_status", items: panelFilterOptions(at) },
        {
          key: "premium_traffic",
          label: "premium_traffic_filter_label",
          items: premiumFilterOptions(at),
        },
        {
          key: "tariff_filter",
          label: "audience_tariff",
          items: [
            any,
            { value: "trial", label: at("audience_tariff_trial") },
            { value: "no_subscription", label: at("audience_tariff_no_subscription") },
            { value: "no_tariff", label: at("audience_tariff_no_tariff") },
            ...Object.entries(tariffs).map(([value, label]) => ({
              value: "tariff:" + value,
              label,
            })),
          ],
        },
        {
          key: "payments",
          label: "users_advanced_payments",
          items: [
            anyEmpty,
            { value: "paid", label: at("users_advanced_paid") },
            { value: "unpaid", label: at("users_advanced_unpaid") },
          ],
        },
        {
          key: "source",
          label: "users_advanced_source",
          items: [anyEmpty, ...userSourceOptions(at)],
        },
        { key: "q", label: "audience_user_search" },
      ],
    },
    {
      title: "audience_dates",
      fields: ["registered_from", "registered_to", "expires_from", "expires_to"].map((key) => ({
        key,
        label: "users_advanced_" + key,
        type: "date" as const,
      })),
    },
    {
      title: "users_advanced_connection",
      fields: [
        {
          key: "platform",
          label: "users_advanced_platform",
          items: [anyEmpty, ...PLATFORMS.map((value) => ({ value, label: value }))],
        },
        { key: "device", label: "users_advanced_device" },
        { key: "squad", label: "users_advanced_squad" },
        { key: "client", label: "users_advanced_client" },
        {
          key: "app",
          label: "broadcast_client_app",
          items: [anyEmpty, ...broadcastClients.map((c) => ({ value: c.key, label: c.name }))],
        },
        {
          key: "comparison",
          label: "audience_compare",
          items: [
            { value: "lt", label: at("audience_cmp_lt") },
            { value: "eq", label: at("audience_cmp_eq") },
            { value: "gte", label: at("audience_cmp_gte") },
          ],
        },
        { key: "version", label: "audience_version" },
      ],
    },
  ];
}

/** Version and comparison only mean something together with an app. */
export function audienceFieldVisible(key: string, rules: Record<string, string>): boolean {
  return !["comparison", "version"].includes(key) || Boolean(rules.app);
}

/** The conditions a saved or draft audience actually sets, with readable values. */
export function audienceConditions(
  at: TranslateFn,
  groups: AudienceFieldGroup[],
  extensions: AudienceExtensionFilter[],
  rules: Record<string, string>,
  ext: Record<string, string>,
  formatDate: (iso: string) => string
): AudienceCondition[] {
  const conditions: AudienceCondition[] = [];
  for (const field of groups.flatMap((group) => group.fields)) {
    const value = rules[field.key];
    if (!value || value === "all" || !audienceFieldVisible(field.key, rules)) continue;
    if (field.key === "comparison" && !rules.version) continue;
    const label =
      field.items?.find((item) => item.value === value)?.label ??
      (field.type === "date" ? formatDate(value) : value);
    conditions.push({ key: field.key, label: at(field.label), value: label });
  }
  for (const field of extensions) {
    const option = field.options.find((item) => item.value === ext[field.id]);
    if (option)
      conditions.push({ key: "ext:" + field.id, label: field.label, value: option.label });
  }
  return conditions;
}

/** Split the stored filters of a saved audience into plain rules and extension values. */
export function audienceRules(filters: Record<string, unknown> | undefined): {
  rules: Record<string, string>;
  ext: Record<string, string>;
} {
  const rules = Object.fromEntries(
    Object.entries(filters ?? {}).filter(
      (entry): entry is [string, string] => typeof entry[1] === "string"
    )
  );
  const extensions = Array.isArray(filters?.extensions) ? filters.extensions : [];
  const ext = Object.fromEntries(
    extensions
      .filter((entry): entry is string => typeof entry === "string" && entry.includes("="))
      .map((entry) => {
        const index = entry.indexOf("=");
        return [entry.slice(0, index), entry.slice(index + 1)];
      })
  );
  return { rules, ext };
}
