import type { components } from "$lib/api/openapi.generated";

export type PluginSupportCategory = components["schemas"]["SupportCategoryOut"];

const builtInCategories = ["other", "billing", "technical", "account"];

export function supportCategoryOptions(
  pluginCategories: readonly PluginSupportCategory[],
  t: (key: string, params?: Record<string, unknown>, fallback?: string) => string
) {
  return [
    ...builtInCategories.map((value) => ({ value, label: t(`wa_support_category_${value}`) })),
    ...pluginCategories.map(({ id, label, label_key: key }) => ({
      value: id,
      label: key ? t(key, {}, label) : label,
    })),
  ];
}
