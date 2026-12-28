<script lang="ts">
  import { Button } from "$components/ui/index.js";
  import SectionSkeleton from "$components/patterns/SectionSkeleton.svelte";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";

  let {
    screen,
    delayed = false,
    t,
  }: {
    screen: LazyScreen<unknown>;
    /** Fade in after a moment, for a page that has no earlier screen to keep up. */
    delayed?: boolean;
    t: (key: string) => string;
  } = $props();
</script>

<main
  class={["content with-nav screen-loading", { "screen-loading-pending": !screen.failed, delayed }]}
  role={screen.failed ? "alert" : undefined}
>
  {#if screen.failed}
    <span>{t("wa_screen_load_failed")}</span>
    <Button onclick={screen.load}>{t("wa_retry")}</Button>
  {:else}
    <SectionSkeleton label={t("wa_loading")} />
  {/if}
</main>

<style>
  .screen-loading:not(.screen-loading-pending) {
    display: flex;
    flex-direction: column;
    gap: var(--role-space-3, 12px);
    align-items: center;
    justify-content: center;
    min-height: 40vh;
    color: var(--muted);
    font-size: 13px;
    animation: none;
  }

  .screen-loading-pending.delayed {
    /* Avoid a second entrance when the chunk is already cached. */
    animation: screen-loading-reveal 0.2s ease-out 0.3s backwards;
  }

  @keyframes screen-loading-reveal {
    from {
      opacity: 0;
    }

    to {
      opacity: 1;
    }
  }
</style>
