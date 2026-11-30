<script lang="ts">
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import type { components } from "$lib/api/openapi.generated";
  import { readBannerPreview } from "$lib/webapp/bannerPreview";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  type Props = { api?: ApiClient["api"]; language: string };
  let { api, language }: Props = $props();
  let banners = $state<components["schemas"]["BannerVisibleItem"][]>([]);
  const preview = readBannerPreview();
  const visible = $derived(
    preview ? [preview.banner, ...banners.filter((item) => item.id !== preview.banner.id)] : banners
  );
  $effect(() => {
    const request = api;
    if (!request) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let active = false;
    async function refresh() {
      if (stopped || active || !request) return;
      clearTimeout(timer);
      if (document.hidden) return;
      active = true;
      let delay = 60_000;
      try {
        const result = unwrap(await request("/home/banners"));
        if (!stopped) banners = result.banners;
        if (result.next_change_at)
          delay = Math.min(
            delay,
            Math.max(250, Date.parse(result.next_change_at) - Date.now() + 50)
          );
      } catch {
        if (!stopped) banners = [];
      } finally {
        active = false;
        if (!stopped) timer = setTimeout(refresh, delay);
      }
    }
    void refresh();
    document.addEventListener("visibilitychange", refresh);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  });
</script>

{#each visible as banner (banner.id)}
  {@const content =
    banner.texts[banner === preview?.banner ? preview.language : language] ||
    banner.texts.en ||
    banner.texts.ru}
  {#if content}<HomeAnnouncement
      alignWithSubscription
      title={content.title}
      body={content.body}
      tone={banner.tone}
      color={banner.color}
      icon={banner.icon}
      customEmojiId={banner.icon_custom_emoji_id}
    />{/if}
{/each}
