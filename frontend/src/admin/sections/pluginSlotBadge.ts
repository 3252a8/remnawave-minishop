/**
 * Optional attention mark for a compact plugin entry point (the ticket header
 * button on phones). The view itself is mounted only when the panel opens, so the
 * host asks the plugin module directly: `export function slotBadge(view, props)`
 * returning "danger", "warning" or null (or a promise of it).
 */

export type SlotBadge = "danger" | "warning" | null;

type BadgeModule = {
  slotBadge?: (view: string, props: Record<string, unknown>) => unknown;
};

export async function loadSlotBadge(
  entry: string,
  view: string,
  props: Record<string, unknown>
): Promise<SlotBadge> {
  try {
    const module = (await import(/* @vite-ignore */ entry)) as BadgeModule;
    if (typeof module.slotBadge !== "function") return null;
    const value = await module.slotBadge(view, props);
    return value === "danger" || value === "warning" ? value : null;
  } catch {
    // A failing badge never blocks the entry point itself.
    return null;
  }
}
