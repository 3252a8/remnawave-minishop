import {
  groupSectionFields,
  settingsFieldAnchorKey,
  type AdminSettingField,
  type AdminSettingsSection,
  type SettingsSubsection,
} from "./settingsSections";
import { REFERRAL_SETTING_KEYS } from "./tariffSettings";
import { CHECKOUT_EDITOR_SETTING_KEYS, CLASSIC_KEYS } from "./checkoutStoreSettings.svelte";

export type SettingsSearchEntry = {
  key: string;
  sectionId: string;
  subsectionId: string | null;
  label: string;
  description: string;
  pathLabel: string;
  anchorKey: string;
  searchText: string;
  navigationSection?: "tariffs" | "appearance" | "promos";
};

type SettingsSearchTextResolvers = {
  sectionTitle: (id: string) => string;
  at?: (key: string) => string;
  subsectionTitle: (group: SettingsSubsection) => string;
  fieldLabelText: (field: AdminSettingField) => string;
  fieldDescriptionText: (field: AdminSettingField) => string;
};

export function normalizeSettingsSearchText(value: unknown): string {
  return String(value || "")
    .normalize("NFKC")
    .toLocaleLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

export function buildSettingsSearchEntries(
  sections: AdminSettingsSection[],
  resolvers: SettingsSearchTextResolvers
): SettingsSearchEntry[] {
  const entries: SettingsSearchEntry[] = [];
  for (const section of sections) {
    const sectionTitle = resolvers.sectionTitle(section.id);
    for (const group of groupSectionFields(section)) {
      const subsectionId = group.label ? group.id : null;
      const subsectionTitle = group.label ? resolvers.subsectionTitle(group) : "";
      const pathLabel = [sectionTitle, subsectionTitle].filter(Boolean).join(" / ");
      for (const field of group.fields) {
        const programSection =
          section.id === "pricing"
            ? REFERRAL_SETTING_KEYS.includes(field.key)
              ? "referral"
              : field.key.startsWith("PARTNER_")
                ? "partner"
                : null
            : null;
        let fieldPathLabel = programSection ? resolvers.sectionTitle(programSection) : pathLabel;
        const { at } = resolvers;
        if (at && CHECKOUT_EDITOR_SETTING_KEYS.includes(field.key)) {
          fieldPathLabel = [
            sectionTitle,
            at("checkout_layout_library_title"),
            ...(CLASSIC_KEYS.includes(field.key)
              ? [at("checkout_layout_name_classic"), at("checkout_layout_scenario_first_purchase")]
              : [at("checkout_layout_step_template")]),
          ].join(" / ");
        }
        const label = resolvers.fieldLabelText(field);
        const description = resolvers.fieldDescriptionText(field);
        const searchText = normalizeSettingsSearchText(
          [label, description, field.key, fieldPathLabel].filter(Boolean).join(" ")
        );
        entries.push({
          key: field.key,
          sectionId: programSection || section.id,
          subsectionId: programSection ? null : subsectionId,
          label,
          description,
          pathLabel: fieldPathLabel,
          anchorKey: settingsFieldAnchorKey(field.key),
          searchText,
          ...(section.id === "pricing" && !programSection
            ? { navigationSection: "tariffs" as const }
            : section.id === "appearance"
              ? { navigationSection: "appearance" as const }
              : {}),
        });
      }
    }
  }
  return entries;
}

function settingsSearchScore(
  entry: SettingsSearchEntry,
  queryText: string,
  terms: string[]
): number {
  if (!queryText || terms.some((term) => !entry.searchText.includes(term))) return 0;

  const key = normalizeSettingsSearchText(entry.key);
  if (key === queryText) return 1000;
  const label = normalizeSettingsSearchText(entry.label);
  const description = normalizeSettingsSearchText(entry.description);
  const path = normalizeSettingsSearchText(entry.pathLabel);
  let score = 1;

  for (const term of terms) {
    if (label === term) score += 90;
    else if (label.startsWith(term)) score += 70;
    else if (label.includes(term)) score += 48;
    else if (description.includes(term)) score += 28;
    else if (key.includes(term)) score += 18;
    else if (path.includes(term)) score += 8;
  }

  if (label.includes(queryText)) score += 20;
  if (description.includes(queryText)) score += 10;
  return score;
}

/**
 * Search entries for settings a dedicated screen renders instead of the generic
 * list, so each one is found by its own label or variable name and the result
 * scrolls to its row.
 */
export function buildSectionFieldSearchEntries(
  keys: readonly string[],
  fieldsByKey: ReadonlyMap<string, AdminSettingField>,
  target: { sectionId: string; pathLabel: string },
  resolvers: Pick<SettingsSearchTextResolvers, "fieldLabelText" | "fieldDescriptionText">
): SettingsSearchEntry[] {
  return keys.flatMap((key) => {
    const field = fieldsByKey.get(key);
    if (!field) return [];
    const label = resolvers.fieldLabelText(field);
    const description = resolvers.fieldDescriptionText(field);
    return [
      {
        key,
        sectionId: target.sectionId,
        subsectionId: null,
        label,
        description,
        pathLabel: target.pathLabel,
        anchorKey: settingsFieldAnchorKey(key),
        searchText: normalizeSettingsSearchText(
          [label, description, key, target.pathLabel].filter(Boolean).join(" ")
        ),
      },
    ];
  });
}

export function searchSettingsEntries(
  entries: SettingsSearchEntry[],
  query: string,
  limit = 8
): SettingsSearchEntry[] {
  const queryText = normalizeSettingsSearchText(query);
  if (!queryText) return [];
  const terms = queryText.split(" ").filter(Boolean);
  return entries
    .map((entry, index) => ({
      entry,
      index,
      score: settingsSearchScore(entry, queryText, terms),
    }))
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .slice(0, limit)
    .map((item) => item.entry);
}
