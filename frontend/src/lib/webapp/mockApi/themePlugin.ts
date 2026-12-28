/**
 * The demo's plugin of the theme editor: the demo has no server to run plugins, so the
 * preview draws a block with the name in its place (UserExtensionSlot.svelte). It is in the
 * editor's list and in the preview only, not in the cabinet nor in «Plugins».
 */
const SLOTS = [
  { view: "banner", label: "Баннер", screen: "home", target: "user.home.subscription" },
  { view: "entry", label: "Вход в раздел", screen: "invite", target: "user.invite.gifts" },
];

export const DEMO_THEME_PLUGIN = {
  demo: {
    enabled: true,
    name: "Демо-плагин",
    user_blocks: SLOTS.map(({ view, label, screen, target }, order) => ({
      block: `plugin.demo.${view}`,
      screen,
      label,
      target,
      placement: "before",
      order,
    })),
  },
};

export function demoThemePlugins(search: string) {
  if (new URLSearchParams(search).get("preview") !== "builder") return [];
  const views = SLOTS.map(({ view, label, target }, order) => ({
    id: view,
    view,
    label: `${DEMO_THEME_PLUGIN.demo.name} · ${label}`,
    order,
    target,
    placement: "before",
  }));
  return [{ id: "demo", digest: "", entry: "", styles: [], views }];
}
