<script lang="ts">
  import { Button, Spinner } from "$components/ui/index.js";
  import type { LazyScreen } from "$lib/webapp/lazyScreen.svelte.js";

  /**
   * Placeholder for a screen whose code is still downloading.
   *
   * Screens are fetched on first open, so this is what the customer sees for
   * the fraction of a second between tapping a tab and its chunk arriving —
   * and for longer on a bad connection, which is why it says what it is doing.
   */
  let { screen, t }: { screen: LazyScreen<unknown>; t: (key: string) => string } = $props();
</script>

<main
  class="content with-nav screen-loading"
  class:screen-loading-pending={!screen.failed}
  role={screen.failed ? "alert" : "status"}
  aria-live="polite"
>
  {#if screen.failed}
    <span>{t("wa_screen_load_failed")}</span>
    <Button onclick={screen.load}>{t("wa_retry")}</Button>
  {:else}
    <Spinner size="lg" />
    <span>{t("wa_loading")}</span>
  {/if}
</main>

<style>
  .screen-loading {
    display: flex;
    flex-direction: column;
    gap: 12px;
    align-items: center;
    justify-content: center;
    min-height: 40vh;
    color: var(--muted);
    font-size: 13px;
    animation: none;
  }

  .screen-loading-pending {
    /* Not the section entrance every .content runs: when the chunk arrives
       quickly, the real screen would make a second entrance right after it.
       The placeholder stays transparent for a moment instead, so a fast load
       reads as one entrance of the real screen and a slow one still shows
       what is happening. */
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
