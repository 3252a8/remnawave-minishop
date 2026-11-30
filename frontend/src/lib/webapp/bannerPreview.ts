import type { components } from "$lib/api/openapi.generated";

type Banner = components["schemas"]["BannerVisibleItem"];
const key = "minishop-banner-preview-v1";
export function openBannerPreview(target: string, banner: Banner, language: string): void {
  const id = crypto.randomUUID();
  localStorage.setItem(
    key,
    JSON.stringify({ id, banner, language, expires: Date.now() + 600_000 })
  );
  const url = new URL(target, location.href);
  url.searchParams.set("banner_preview", id);
  window.open(url, "_blank", "noopener");
}
export function readBannerPreview(): { banner: Banner; language: string } | null {
  const id = new URLSearchParams(location.search).get("banner_preview");
  if (!id) return null;
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    if (value?.id === id && value.expires > Date.now() && value.banner?.texts) return value;
  } catch {
    /* A browser can deny storage access. */
  }
  return null;
}
