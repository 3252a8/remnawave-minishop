<script lang="ts">
  import AvatarImage from "$components/patterns/webapp/AvatarImage.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { StatusMessage } from "$components/patterns/webapp/index.js";
  import { UserRound } from "$components/ui/icons.js";
  import {
    acceptArrival,
    arrivalState,
    arrivalStop,
    leaveArrival,
    loadArrival,
  } from "$lib/webapp/arrival.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import type { BrandConfig, Translate } from "$lib/webapp/types.js";
  import ArrivalBrand from "./ArrivalBrand.svelte";
  import ArrivalTold from "./ArrivalTold.svelte";

  // A signed-in person decides here, before the cabinet: what came, to which account, and
  // after that the next step. Nothing else is on the page to answer.
  let {
    api,
    brand,
    brandTitle,
    account,
    avatar = "",
    avatarFallback = "",
    language,
    onaccepted,
    oninstall,
    onhome,
    onfamily,
    onsignout,
    t,
  }: {
    api: ApiClient["api"];
    brand: BrandConfig;
    brandTitle: string;
    /** The account that will get it, as the person knows it. */
    account: string;
    avatar?: string;
    avatarFallback?: string;
    language: string;
    onaccepted: () => unknown;
    oninstall: () => void;
    onhome: () => void;
    /** The screen of sharing: the way on from an own link and from access that is open already. */
    onfamily: () => void;
    /** Another account can be chosen only where signing out is possible. */
    onsignout?: () => void;
    t: Translate;
  } = $props();

  const { current, accepted, problem, busy, loading, loaded } = $derived(arrivalState);
  const gift = $derived(current?.kind === "gift");
  const toFamily = $derived(
    problem?.key === "wa_family_own_link" || problem?.key === "wa_family_already_open"
  );
  const actionLabel = $derived.by(() => {
    if (problem?.retry) return t("wa_retry");
    if (gift) return t(busy ? "wa_gift_activating" : "wa_gift_activate");
    return t("wa_family_accept");
  });

  function act() {
    // A failed acceptance is repeated as it was; a page that did not load is read again.
    if (arrivalStop() && current) void loadArrival(api, current, language);
    else void acceptArrival(api, onaccepted);
  }
  function leave(next?: () => void) {
    leaveArrival();
    next?.();
  }
</script>

<main class="phone-screen auth-screen arrival-screen">
  <div class="auth-card-wrap">
    <ArrivalBrand {brand} {brandTitle} />
    <Card class="arrival-card">
      <ArrivalTold {language} {t} />
      <div class="arrival-actions" aria-live="polite">
        {#if accepted}
          <Button class="wide" disabled={busy} onclick={() => leave(oninstall)}
            >{t("wa_family_install")}</Button
          >
          <Button variant="ghost" class="wide" disabled={busy} onclick={() => leave(onhome)}
            >{t("wa_arrival_go_home")}</Button
          >
        {:else if problem && !problem.retry}
          {#if toFamily}
            <Button class="wide" onclick={() => leave(onfamily)}
              >{t("wa_arrival_open_family")}</Button
            >
          {/if}
          <Button
            variant={toFamily ? "ghost" : "default"}
            class="wide"
            onclick={() => leave(onhome)}>{t("wa_arrival_go_home")}</Button
          >
        {:else}
          <p class="arrival-account">
            <span class="arrival-avatar">
              <UserRound size={17} aria-hidden="true" />
              <AvatarImage src={avatar} fallbackSrc={avatarFallback}>
                {#snippet placeholder()}{/snippet}
              </AvatarImage>
            </span>
            <span>
              <small>{t(gift ? "wa_arrival_account_gift" : "wa_arrival_account")}</small>
              <b>{account}</b>
            </span>
            {#if onsignout}
              <button type="button" class="link-button" disabled={busy} onclick={onsignout}
                >{t("wa_arrival_other_account")}</button
              >
            {/if}
          </p>
          {#if problem && !arrivalStop()}<StatusMessage error>{t(problem.key)}</StatusMessage>{/if}
          <Button class="wide" disabled={busy || loading || !loaded} onclick={act}
            >{actionLabel}</Button
          >
          <Button variant="ghost" class="wide" disabled={busy} onclick={() => leave()}
            >{t("wa_family_later")}</Button
          >
        {/if}
      </div>
    </Card>
  </div>
</main>

<style>
  .arrival-screen :global(.card.arrival-card) {
    display: grid;
    min-width: 0;
    padding: 28px 20px 16px;
    gap: 24px;
  }
  .arrival-actions {
    display: grid;
    min-width: 0;
    gap: 8px;
  }
  .arrival-account {
    display: flex;
    align-items: center;
    min-width: 0;
    margin: 0 0 8px;
    padding: 12px 0 0;
    gap: 10px;
    border-top: 1px solid var(--border);
    font-size: 14px;
  }
  .arrival-account > span:nth-child(2) {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 1px;
  }
  .arrival-account small {
    color: var(--muted);
    font-size: 12px;
  }
  .arrival-account b {
    overflow-wrap: anywhere;
    font-weight: 600;
  }
  .arrival-account .link-button {
    flex: none;
  }
  .arrival-avatar {
    position: relative;
    display: grid;
    flex: none;
    width: 34px;
    height: 34px;
    overflow: hidden;
    place-items: center;
    border-radius: 999px;
    background: var(--surface-muted);
    color: var(--muted);
  }
  .arrival-avatar :global(img) {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
