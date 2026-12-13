import { getContext, setContext } from "svelte";
import type { ApiClient } from "./publicApi";
import type { CustomEmojiMediaLoader } from "$lib/richtext/types";

export type BannerTone = "info" | "warning" | "danger" | "success";
export type BannerAppearance = {
  tone: BannerTone;
  color: string;
  icon: string;
  customEmojiId: string;
};
export function parseMaintenanceAppearance(value: unknown): BannerAppearance {
  const empty: BannerAppearance = { tone: "warning", color: "", icon: "", customEmojiId: "" };
  try {
    const data = typeof value === "string" ? JSON.parse(value) : value;
    if (data && typeof data === "object")
      return {
        tone: ["info", "success", "warning", "danger"].includes(data.tone) ? data.tone : "warning",
        color: typeof data.color === "string" ? data.color : "",
        icon: typeof data.icon === "string" ? data.icon : "",
        customEmojiId:
          typeof data.icon_custom_emoji_id === "string" ? data.icon_custom_emoji_id : "",
      };
  } catch {
    /* Old installations use the default warning style. */
  }
  return empty;
}
const mediaKey = Symbol("banner-emoji-media");

export function provideBannerMedia(apiBlob: ApiClient["apiBlob"]) {
  setContext<CustomEmojiMediaLoader>(mediaKey, (id, signal) =>
    apiBlob(`/home/banner-emoji/${encodeURIComponent(id)}`, { signal })
  );
}

export function getBannerMedia(): CustomEmojiMediaLoader | undefined {
  return getContext<CustomEmojiMediaLoader | undefined>(mediaKey);
}
