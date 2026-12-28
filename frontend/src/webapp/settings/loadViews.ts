/** The code of the views of «Settings» (views.ts), loaded once for a theme that has any. */
export type SettingsViews = typeof import("./views");

let loading: Promise<SettingsViews> | null = null;

export function loadSettingsViews(): Promise<SettingsViews> {
  loading ??= import("./views").catch((error: unknown) => {
    loading = null;
    throw error;
  });
  return loading;
}
