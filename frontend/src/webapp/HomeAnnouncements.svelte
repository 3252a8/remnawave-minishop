<script lang="ts">
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import type { components } from "$lib/api/openapi.generated";
  import { readBannerPreview } from "$lib/webapp/bannerPreview";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import type { Translate } from "$lib/webapp/types";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  import HomeBannerClose from "./HomeBannerClose.svelte";
  type Props = {
    api?: ApiClient["api"];
    language: string;
    dismissals: HomeBannerDismissals;
    t: Translate;
  };
  let { api, language, dismissals, t }: Props = $props();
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
  {@const dismissible = banner.tone !== "danger" && banner !== preview?.banner}
  {@const bannerKey = `announcement:${banner.id}`}
  {@const content =
    banner.texts[banner === preview?.banner ? preview.language : language] ||
    banner.texts.en ||
    banner.texts.ru}
  {#if content && (!dismissible || dismissals.isVisible(bannerKey))}
    {#snippet dismissAction()}
      <HomeBannerClose {dismissals} {bannerKey} {t} />
    {/snippet}
    <HomeAnnouncement
      alignWithSubscription
      title={content.title}
      body={content.body}
      tone={banner.tone}
      color={banner.color}
      icon={banner.icon}
      customEmojiId={banner.icon_custom_emoji_id}
      action={dismissible ? dismissAction : undefined}
    />{/if}
{/each}
