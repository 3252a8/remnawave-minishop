/** UI composition v1: ordering is stable and ambiguous replacements fail open to Core. */
export type Placement = "before" | "after" | "replace";
export interface UiContribution {
  id: string;
  target: string;
  order?: number;
  placement?: string;
}

/** Device filters apply per instance, before replacement conflict resolution. */
export function matchesDeviceType(
  item: { device_types?: readonly string[] },
  context: Record<string, unknown>
): boolean {
  if (!item.device_types?.length) return true;
  const device = context.device;
  if (!device || typeof device !== "object") return false;
  const type = "device_type" in device ? device.device_type : "unknown";
  return typeof type === "string" && item.device_types.includes(type);
}

/** The points of older plugins and the screens they stand on, under the screen's own. */
export const OLDER_POINTS: Readonly<Record<string, string>> = {
  "user.subscription.actions": "home",
  "user.profile.actions": "settings",
  "user.install.blocks": "install",
};

/** The screen of the Mini App a point stands on, or "". */
export function screenOfPoint(target: string): string {
  if (!target.startsWith("user.")) return "";
  return OLDER_POINTS[target] ?? target.split(".")[1];
}

/** The views of plugins that stand on the points of a screen, each named by its plugin. */
export function slotsOf<V extends { id: string; target?: string }, P extends { id: string }>(
  plugins: readonly (P & { views?: V[] })[]
) {
  return plugins.flatMap((plugin) =>
    (plugin.views || [])
      .filter((view) => view.target !== "page")
      .map((view) => ({
        ...view,
        id: `${plugin.id}:${view.id}`,
        target: view.target ?? "",
        plugin,
        view,
      }))
  );
}

export function composeUi<T extends UiContribution>(items: readonly T[], target: string) {
  const sorted = items
    .filter((item) => item.target === target)
    .sort((a, b) => (a.order ?? 100) - (b.order ?? 100) || a.id.localeCompare(b.id));
  const replacements = sorted.filter((item) => item.placement === "replace");
  return {
    before: sorted.filter((item) => item.placement === "before"),
    after: sorted.filter((item) => !item.placement || item.placement === "after"),
    replacement: replacements.length === 1 ? replacements[0] : null,
    conflict: replacements.length > 1,
  };
}

/** The address of another page: the tab of a plugin stays with the page it was opened on. */
export function searchWithoutExtensionTab(search = window.location.search): string {
  const query = new URLSearchParams(search);
  query.delete("extensionTab");
  const rest = query.toString();
  return rest ? `?${rest}` : "";
}

export function selectExtensionTab(tabs: readonly { id: string }[], search: string): string {
  const id = new URLSearchParams(search).get("extensionTab") || "";
  return tabs.some((tab) => tab.id === id) ? id : "";
}
