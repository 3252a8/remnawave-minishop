<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { Clock, Crown, Gauge, RefreshCw, Smartphone } from "$components/ui/icons.js";
  import { familyDevices, sentence, type FamilyAccess } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyFace from "./FamilyFace.svelte";

  // The side of the invited person: who gives the access, what it has, and the two ways on.
  let {
    access,
    paused = false,
    oninstall,
    onbuy,
    onleave,
    language,
    t,
  }: {
    access: FamilyAccess;
    paused?: boolean;
    oninstall: () => void;
    onbuy: () => void;
    onleave: () => void;
    language: string;
    t: Translate;
  } = $props();

  const devices = $derived.by(() => {
    const { occupied, devices: total } = access;
    if (occupied === null || occupied === undefined || !total)
      return sentence(familyDevices(t, language, total));
    return t("wa_family_occupied", { used: occupied, total });
  });
</script>

<Card class="family-access">
  <div class="giver">
    <FamilyFace
      name={access.owner_name || "?"}
      avatar={access.owner_avatar_url ?? ""}
      index={0}
      size={64}
    />
    <h2>
      {access.owner_name
        ? t("wa_family_shares", { name: access.owner_name })
        : t("wa_family_shares_unnamed")}
    </h2>
  </div>
  <ul>
    {#if paused}
      <li><Clock size={19} aria-hidden="true" />{t("wa_family_paused_access")}</li>
    {:else}
      <li><Smartphone size={19} aria-hidden="true" />{devices}</li>
      {#if access.share_premium}
        <li><Crown size={19} aria-hidden="true" />{t("wa_family_access_premium")}</li>
      {/if}
      {#if access.shares_traffic}
        <li><Gauge size={19} aria-hidden="true" />{t("wa_family_access_traffic")}</li>
      {/if}
      <li><RefreshCw size={19} aria-hidden="true" />{t("wa_family_access_renews")}</li>
    {/if}
  </ul>
  {#if !paused}
    <Button class="wide" onclick={oninstall}>{t("wa_family_install")}</Button>
  {/if}
</Card>

<Card class="family-access is-own">
  <div class="own">
    <h2>
      {t(
        paused
          ? "wa_family_own_plan_paused"
          : access.devices
            ? "wa_family_own_plan"
            : "wa_family_own_plan_unlimited"
      )}
    </h2>
    <p>{t("wa_family_own_plan_hint")}</p>
  </div>
  <Button variant={paused ? "default" : "secondary"} class="wide" onclick={onbuy}
    >{t("wa_family_choose_plan")}</Button
  >
  <Button variant="ghost" class="wide family-danger" onclick={onleave}
    >{t("wa_family_leave")}</Button
  >
</Card>

<style>
  :global(.card.family-access) {
    display: grid;
    min-width: 0;
    gap: 16px;
  }
  .giver {
    display: grid;
    justify-items: center;
    padding-top: 8px;
    gap: 12px;
    text-align: center;
  }
  h2,
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  h2 {
    font-size: 16px;
    font-weight: 700;
    line-height: 1.3;
  }
  .giver h2 {
    font-size: 19px;
  }
  .own {
    display: grid;
    gap: 6px;
  }
  p {
    color: var(--muted);
    font-size: 14px;
    line-height: 1.5;
  }
  ul {
    display: grid;
    margin: 0;
    padding: 0;
    gap: 12px;
    list-style: none;
  }
  li {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    line-height: 1.4;
  }
  li :global(svg) {
    flex: none;
    color: var(--accent);
  }
  :global(.card.family-access .family-danger) {
    color: var(--danger);
  }
  @media (min-width: 720px) {
    ul {
      width: min(360px, 100%);
      justify-self: center;
    }
    :global(.card.family-access > .wide) {
      width: min(360px, 100%);
      justify-self: center;
    }
    :global(.card.family-access.is-own) {
      grid-template-columns: auto auto 1fr;
    }
    .own {
      grid-column: 1 / -1;
    }
    :global(.card.family-access.is-own > .wide) {
      width: auto;
      min-width: 200px;
      justify-self: start;
    }
  }
</style>
