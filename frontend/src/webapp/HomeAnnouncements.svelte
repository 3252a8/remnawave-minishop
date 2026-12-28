<script lang="ts">
  import { untrack } from "svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import { cachedHomeItems, cacheHomeBanners, homeFeed } from "$lib/webapp/homeFeedCache";
  import type { components } from "$lib/api/openapi.generated";
  import { readBannerPreview } from "$lib/webapp/bannerPreview";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import { HOME_BANNER_POLL_MS, homeBannerPollDelay } from "$lib/webapp/homeBannerPolling";
  import type { Translate } from "$lib/webapp/types";
  import { ChevronDown, Megaphone } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import { unitPluralBucket } from "$lib/webapp/plurals";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  import HomeBannerClose from "./HomeBannerClose.svelte";
  type Props = {
    api?: ApiClient["api"];
    /** Keeps the list between visits to home (homeFeedCache.ts). */
    account?: string;
    language: string;
    dismissals: HomeBannerDismissals;
    t: Translate;
    /** A banner's button: checkout with its promo code, on its plan when it names one. */
    onaction?: (code: string, planId: string | null) => void;
  };
  let { api, account = "", language, dismissals, t, onaction }: Props = $props();
  const feed = homeFeed(untrack(() => account));
  let banners = $state<components["schemas"]["BannerVisibleItem"][]>(cachedHomeItems(feed.banners));
  const preview = readBannerPreview();
  // Critical notices first, then warnings; the server order holds within a tone.
  const severity: Record<string, number> = { danger: 0, warning: 1 };
  const ordered = $derived(
    [...banners].sort((a, b) => (severity[a.tone] ?? 2) - (severity[b.tone] ?? 2))
  );
  const visible = $derived(
    preview ? [preview.banner, ...ordered.filter((item) => item.id !== preview.banner.id)] : ordered
  );
  const rows = $derived(
    visible.flatMap((banner) => {
      const shownAs = preview && banner === preview.banner ? preview.language : null;
      const isPreview = shownAs !== null;
      const dismissible = banner.tone !== "danger" && !isPreview;
      const key = `announcement:${banner.id}`;
      const content = banner.texts[shownAs ?? language] || banner.texts.en || banner.texts.ru;
      if (!content || (dismissible && !dismissals.isVisible(key))) return [];
      const urgent = isPreview || banner.tone === "danger" || banner.tone === "warning";
      // The server sends an action only to a customer who can use it.
      const action = banner.action && content.button?.trim() && onaction ? banner.action : null;
      return [{ banner, content, dismissible, key, urgent, action }];
    })
  );
  // Failures and warnings always stay open; of the ordinary notices only the
  // first one shows, the rest fold into one row until the user opens them.
  let expanded = $state(false);
  const folded = $derived.by(() => {
    if (expanded) return new Set<number>();
    const ordinary = rows.filter((row) => !row.urgent).slice(1);
    return new Set(ordinary.map((row) => row.banner.id));
  });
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
      // Keep what is shown until the answer replaces it: clearing an expired list
      // first made the banners of an open home vanish for every minute poll.
      active = true;
      let delay = HOME_BANNER_POLL_MS;
      try {
        const result = unwrap(await request("/home/banners"));
        if (!stopped) {
          const next = Array.isArray(result.banners) ? result.banners : [];
          cacheHomeBanners(feed, next, result.next_change_at);
          banners = cachedHomeItems(feed.banners);
        }
        delay = homeBannerPollDelay(result.next_change_at);
      } catch {
        if (!stopped) banners = cachedHomeItems(feed.banners);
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

{#each rows as row (row.banner.id)}
  {#if !folded.has(row.banner.id)}
    {#snippet dismissAction()}
      <HomeBannerClose {dismissals} bannerKey={row.key} {t} />
    {/snippet}
    {#snippet bannerButton()}
      {const action = $derived(row.action)}
      {#if action}
        <Button
          type="button"
          class="announcement-action"
          data-webapp-action="banner-checkout-promo"
          onclick={() => onaction?.(action.promo_code, action.plan_id ?? null)}
          >{row.content.button}</Button
        >
      {/if}
    {/snippet}
    <HomeAnnouncement
      alignWithSubscription
      title={row.content.title}
      body={row.content.body}
      tone={row.banner.tone}
      color={row.banner.color}
      icon={row.banner.icon}
      customEmojiId={row.banner.icon_custom_emoji_id}
      action={row.dismissible ? dismissAction : undefined}
      below={row.action ? bannerButton : undefined}
    />{/if}
{/each}
{#if folded.size}
  <button
    type="button"
    class="announcement-more"
    aria-expanded="false"
    data-webapp-action="show-more-banners"
    onclick={() => (expanded = true)}
  >
    <Megaphone class="announcement-more-icon" size={20} aria-hidden="true" />
    <span
      >{t(`wa_home_banners_more_${unitPluralBucket(folded.size, language)}`, {
        count: folded.size,
      })}</span
    >
    <ChevronDown size={18} aria-hidden="true" />
  </button>
{/if}

<style>
  /* One slim row in the place of the folded notices, on the same icon axis as
     the banners and the subscription card. */
  .announcement-more {
    display: grid;
    grid-template-columns: var(--home-status-icon-column, 26px) minmax(0, 1fr) auto;
    align-items: center;
    column-gap: var(--home-status-gap, 12px);
    width: 100%;
    min-height: 44px;
    padding: 8px 16px 8px var(--home-status-inset, 16px);
    border: 1px solid var(--border);
    border-radius: var(--role-radius-card, var(--radius));
    background: var(--role-surface-raised, var(--panel));
    color: var(--text);
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    text-align: start;
    cursor: pointer;
  }
  .announcement-more:hover {
    border-color: color-mix(in srgb, var(--info) 30%, var(--border));
  }
  .announcement-more:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .announcement-more :global(.announcement-more-icon) {
    justify-self: center;
    color: color-mix(in srgb, var(--info) 48%, var(--text));
  }
  .announcement-more > span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .announcement-more > :global(svg:last-child) {
    color: var(--muted);
  }
  /* A solid button across the banner, as tall as the home actions. */
  :global(.announcement .announcement-action) {
    width: 100%;
    min-height: 44px;
  }
</style>
