import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";
import type { components } from "$lib/api/openapi.generated";
import { jsonBody } from "../demoMockRuntime";

type Item = components["schemas"]["BannerAdminItem"];
const key = "minishop-demo-home-banners-v1";
const dismissalsKey = "minishop-demo-home-banner-dismissals";

export function demoDismissedHomeBanners(): string[] {
  return JSON.parse(sessionStorage.getItem(dismissalsKey) || "[]") as string[];
}
const presets = ["maintenance", "incident", "holiday", "promo"] as const;
const templates = Object.fromEntries(
  presets.map((name) => [
    name,
    Object.fromEntries(
      Object.entries({ ru, en }).map(([lang, locale]) => [
        lang,
        {
          title: locale[`admin_banners_${name}_title`],
          body: locale[`admin_banners_${name}_body`],
          button: name === "promo" ? locale.admin_banners_promo_button : "",
        },
      ])
    ),
  ])
);
const demo: Item[] = [
  {
    id: 1,
    revision: 1,
    enabled: true,
    tone: "info",
    color: null,
    icon: null,
    icon_custom_emoji_id: null,
    starts_at: null,
    ends_at: null,
    texts: templates.maintenance,
    audience_targets: [],
    action: null,
  },
];

export function homeBannersResponse(path: string, options: RequestInit): unknown {
  if (path === "/home/banner-dismissals") {
    const dismissed = demoDismissedHomeBanners();
    if (options.method !== "POST") return { ok: true, dismissed };
    const { banner_key } = jsonBody(options);
    if (typeof banner_key !== "string") return { ok: false, error: "invalid_banner_key" };
    if (!dismissed.includes(banner_key)) {
      sessionStorage.setItem(dismissalsKey, JSON.stringify([...dismissed, banner_key]));
    }
    return { ok: true, banner_key };
  }
  if (path !== "/home/banners" && path !== "/admin/home/banners") return undefined;
  const stored = localStorage.getItem(key);
  const storedRows: Item[] = stored ? JSON.parse(stored) : demo;
  const rows = storedRows.map((row) => ({ ...row, audience_targets: row.audience_targets ?? [] }));
  if (path === "/home/banners") {
    const visibleToDemo = rows.filter(
      (row) =>
        row.enabled && (!row.audience_targets.length || row.audience_targets.includes("active"))
    );
    const now = Date.now();
    const active = visibleToDemo.filter(
      (row) =>
        (!row.starts_at || Date.parse(row.starts_at) <= now) &&
        (!row.ends_at || Date.parse(row.ends_at) > now)
    );
    const upcoming = visibleToDemo
      .flatMap((row) => [row.starts_at, row.ends_at])
      .filter((v): v is string => !!v && Date.parse(v) > now)
      .sort();
    return {
      ok: true,
      banners: active.map(({ id, tone, texts, color, icon, icon_custom_emoji_id, action }) => ({
        id,
        tone,
        texts,
        color,
        icon,
        icon_custom_emoji_id,
        // The demo has no promo codes to check: the button opens checkout's usual choice.
        action: action ? { kind: action.kind, promo_code: action.promo_code, plan_id: null } : null,
      })),
      next_change_at: upcoming[0] || null,
    };
  }
  if (options.method !== "POST") return { ok: true, banners: rows, templates };
  const body = jsonBody(options);
  const existing = rows.find((row) => row.id === body.id);
  if (body.id && (!existing || existing.revision !== body.revision))
    return { ok: false, error: "banner_changed" };
  const saved = {
    ...body,
    id: existing?.id || Math.max(0, ...rows.map((row) => row.id)) + 1,
    revision: (existing?.revision || 0) + 1,
    audience_targets: body.audience_targets ?? existing?.audience_targets ?? [],
  };
  localStorage.setItem(key, JSON.stringify([saved, ...rows.filter((row) => row.id !== saved.id)]));
  return { ok: true, ...saved };
}
