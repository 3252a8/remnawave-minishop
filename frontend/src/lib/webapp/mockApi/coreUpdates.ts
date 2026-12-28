import type { components } from "$lib/api/openapi.generated";

// A demo scenario of the theme check before an update (`?mock=core-update-themes`):
// a theme of the first contract (the built-in ones are drawn by the core and
// change with it).
const demoThemeWarning: components["schemas"]["ThemeUpdateWarning"] = {
  key: "retro",
  names: { ru: "Ретро", en: "Retro" },
  active: true,
  level_before: "broken",
  level_after: "broken",
  lost_total: 1,
  lost: [
    {
      name: ".install-app-button",
      verdict: "missing",
      rules: 3,
      selectors: [".theme-key-retro .install-app-button"],
      replacement: "",
      since: "3.9.0",
      reason: "install.picker",
    },
  ],
};

let started = 0;
let jobTag = "";
let notifications: boolean | undefined;

export function coreUpdateResponse(path: string, options: RequestInit) {
  if (!path.startsWith("/admin/core-updates")) return undefined;
  const scenario = new URLSearchParams(location.search).get("mock");
  const bundled = scenario === "core-update-bundled" || scenario === "core-update-bundled-dev";
  const currentDev = scenario === "core-update-current" || scenario === "core-update-bundled-dev";
  const demo =
    scenario === "core-update" ||
    scenario === "core-update-themes" ||
    scenario === "core-update-offline" ||
    scenario === "core-update-bundled" ||
    (scenario === "core-update-bundled-dev" &&
      new URLSearchParams(location.search).has("published"));
  const body = JSON.parse(String(options.body || "{}"));
  if (path.endsWith("/changes")) {
    const revision = "b4c7cd7c82ab12f9928e867f30eddeff9e6cf962";
    const changes: components["schemas"]["UpdateChanges"] = {
      base: currentDev ? "b38dce21" : "7a51b934",
      target: body.revision,
      status: "ahead",
      total: 2,
      entries: [
        {
          category: "added",
          text: "В баннер на главной можно добавить кнопку оплаты с общим кодом активации. Текст кнопки задаётся для каждого языка с заголовком.",
          revisions: [revision],
          pulls: [157],
        },
        {
          category: "upgrade",
          text: "Миграция 0154_home_banner_action добавляет баннерам на главной необязательную кнопку.",
          revisions: [],
          pulls: [],
        },
      ],
      themes: scenario === "core-update-themes" ? [demoThemeWarning] : [],
      commits: [
        {
          revision: body.revision,
          title: "feat(webapp): add activation-code actions to home banners",
          pull: 157,
        },
        {
          revision,
          title: "feat(webapp): add a checkout-with-activation-code button to home banners",
          pull: 157,
        },
      ],
    };
    return { ok: true, changes };
  }
  if (path.endsWith("/notifications")) notifications = body.enabled === true;
  if (path.endsWith("/apply")) {
    started = Date.now();
    jobTag = body.tag;
  }
  const elapsed = Date.now() - started;
  const phase = !started
    ? ""
    : elapsed < 1000
      ? "queued"
      : elapsed < 5500
        ? "pulling"
        : elapsed < 8500
          ? "migrating"
          : elapsed < 12500
            ? "starting"
            : "complete";
  const tag = phase === "complete" ? jobTag : currentDev ? "dev" : "latest";
  const target = body.tag || tag;
  const available = (demo && phase !== "complete") || target !== tag;
  const state: components["schemas"]["CoreUpdateState"] = {
    current: currentDev
      ? "dev+gb38dce21"
      : demo && phase !== "complete"
        ? "v3.8.5+g7a51b934"
        : "v3.8.6+gb38dce21",
    current_published_at:
      demo && phase !== "complete" ? "2026-11-13T10:39:34Z" : "2026-11-20T20:38:56Z",
    tag,
    release: {
      tag: target,
      revision: "b".repeat(40),
      version: target === "latest" ? "v3.8.6" : target,
      published_at: "2026-11-20T20:38:56Z",
    },
    available,
    official: true,
    installable: !bundled,
    executor: scenario === "core-update",
    notifications: notifications ?? !currentDev,
    phase,
    job_tag: jobTag,
  };
  return { ok: true, state };
}
