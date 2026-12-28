<script lang="ts">
  import type { Snippet } from "svelte";
  import { Info, TriangleAlert, CheckCircle2, CircleX } from "$components/ui/icons.js";
  import EmojiGlyph from "$lib/telegramEmoji/EmojiGlyph.svelte";
  import { getBannerMedia, type BannerTone } from "$lib/webapp/bannerAppearance";
  type Props = {
    title: string;
    body?: string;
    tone?: BannerTone;
    period?: string;
    color?: string | null;
    icon?: string | null;
    customEmojiId?: string | null;
    alignWithSubscription?: boolean;
    children?: Snippet;
    below?: Snippet;
    action?: Snippet;
  };
  let {
    title,
    body = "",
    tone = "info",
    period = "",
    color,
    icon,
    customEmojiId,
    children,
    below,
    action,
    alignWithSubscription = false,
  }: Props = $props();
  const loadCustomEmojiMedia = getBannerMedia();
  const Icon = $derived(
    { info: Info, warning: TriangleAlert, danger: CircleX, success: CheckCircle2 }[tone]
  );
  const statusIconSize = "var(--home-status-icon-size, 23px)";
  const accent = $derived(color && /^#[a-f0-9]{6}$/i.test(color) ? color : undefined);
</script>

<article
  class={[
    "announcement",
    { "subscription-aligned": alignWithSubscription, "with-action": !!action },
  ]}
  data-part="home.banner"
  data-tone={tone}
  style:--banner-accent={accent}
>
  <span class="announcement-icon" aria-hidden="true">
    {#if customEmojiId || icon}
      <EmojiGlyph
        fallback={icon || "✨"}
        {customEmojiId}
        {loadCustomEmojiMedia}
        size={alignWithSubscription ? statusIconSize : 25}
      />
    {:else}<Icon size={alignWithSubscription ? statusIconSize : 24} />{/if}
  </span>
  <div class="copy">
    <strong>{title}</strong>
    {#if body}<p>{body}</p>{/if}
    {#if period}<small>{period}</small>{/if}
    {@render children?.()}
  </div>
  {@render action?.()}
  {#if below}<div class="announcement-below">{@render below()}</div>{/if}
</article>

<style>
  .announcement {
    --tone: var(--info);
    --mark: var(--banner-accent, var(--tone));
    display: grid;
    grid-template-columns: var(--announcement-icon-column, auto) minmax(0, 1fr);
    align-items: start;
    gap: var(--role-space-3, 12px);
    padding: 14px 16px;
    border: 1px solid color-mix(in srgb, var(--mark) 30%, var(--border));
    border-radius: var(--role-radius-card, var(--radius));
    background: color-mix(in srgb, var(--mark) 13%, var(--role-surface-raised, var(--panel)));
    color: var(--text);
  }
  .subscription-aligned {
    --announcement-icon-column: var(--home-status-icon-column);
    /* Same icon column and gap as the subscription card: titles share one line. */
    column-gap: var(--home-status-gap);
    padding-inline-start: var(--home-status-inset);
  }
  .subscription-aligned .copy > strong {
    display: block;
    min-height: 0;
  }
  .subscription-aligned .announcement-icon {
    width: var(--home-status-icon-size);
    height: var(--home-status-icon-size);
  }
  .subscription-aligned .announcement-icon :global(.emoji-glyph) {
    grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  }
  .announcement[data-tone="warning"] {
    --tone: var(--warning);
  }
  .announcement[data-tone="danger"] {
    --tone: var(--danger);
  }
  .announcement[data-tone="success"] {
    --tone: var(--success);
  }
  .announcement-icon {
    display: grid;
    width: 26px;
    height: 26px;
    place-items: center;
    color: color-mix(in srgb, var(--mark) 48%, var(--text));
  }
  .copy {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .announcement-below {
    grid-column: 1 / -1;
    min-width: 0;
  }
  .with-action {
    position: relative;
  }
  .with-action .copy {
    padding-inline-end: 30px;
  }
  /* Title matches the subscription card title (15px); body 14px, period 12px. */
  strong {
    display: grid;
    align-content: center;
    min-height: 26px;
    font-size: 15px;
    line-height: 1.35;
  }
  p,
  small {
    color: color-mix(in srgb, var(--text) 85%, var(--panel));
    margin: 4px 0 0;
    white-space: pre-line;
  }
  p {
    font-size: 14px;
  }
  small {
    display: block;
    font-size: 12px;
  }
</style>
