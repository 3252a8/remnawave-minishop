<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { CreditCard, EyeOff, Gauge, UserPlus } from "$components/ui/icons.js";
  import {
    familyDevices,
    familyPlaces,
    inviteStop,
    type FamilyOffer,
    type FamilyPlan,
  } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyPicture from "./FamilyPicture.svelte";

  // What sharing is, before the first person: a picture with the numbers of this tariff, one
  // action, and how it goes. Where the tariff has no places the action is a tariff that has.
  let {
    plan,
    offer,
    stop,
    canChangeTariff = false,
    oninvite,
    ondevices,
    onchangetariff,
    onbuy,
    language,
    t,
  }: {
    plan: FamilyPlan | null;
    offer: FamilyOffer | null;
    /** Why nobody can be invited now. */
    stop: ReturnType<typeof inviteStop>;
    canChangeTariff?: boolean;
    oninvite: () => void;
    /** The devices screen, where a place is freed; a shop may not have it. */
    ondevices?: () => void;
    onchangetariff: () => void;
    onbuy: () => void;
    language: string;
    t: Translate;
  } = $props();

  const open = $derived(Boolean(plan?.seats));
  const seats = $derived(open ? (plan?.seats ?? 0) : (offer?.seats ?? 2));
  const capacity = $derived(open ? (plan?.capacity ?? 0) : (offer?.devices ?? 0));
  /** The tariff itself limits the devices of one person. */
  const personLimit = $derived((open ? plan : offer)?.person_limit ?? 0);
  const lead = $derived.by(() => {
    if (personLimit)
      return t("wa_family_story_lead_person", {
        devices: familyDevices(t, language, personLimit),
      });
    return t(capacity ? "wa_family_story_lead" : "wa_family_story_lead_unlimited");
  });
  const steps = $derived([
    {
      title: t("wa_family_step_invite"),
      text: t(
        capacity || personLimit
          ? "wa_family_step_invite_hint"
          : "wa_family_step_invite_hint_unlimited"
      ),
    },
    { title: t("wa_family_step_link"), text: t("wa_family_step_link_hint") },
    { title: t("wa_family_step_use"), text: t("wa_family_step_use_hint") },
  ]);
  const facts = $derived([
    { icon: CreditCard, text: t("wa_family_fact_paid") },
    ...(open && plan?.shares_traffic ? [{ icon: Gauge, text: t("wa_family_fact_traffic") }] : []),
    { icon: EyeOff, text: t("wa_family_fact_private") },
  ]);
</script>

<Card class="family-story">
  <FamilyPicture {capacity} {personLimit} {seats} {t} />
  <div class="words">
    <h2>{t("wa_family_story_title")}</h2>
    <p>{lead}</p>
  </div>
  {#if open}
    {#if !stop}
      <Button class="wide" onclick={oninvite}>
        <UserPlus size={17} />
        {t("wa_family_invite")}
      </Button>
      <p class="note">
        {t("wa_family_places_here", { places: familyPlaces(t, language, plan?.seats ?? 0) })}
      </p>
    {:else if stop === "answer"}
      <p class="note">{t("wa_family_panel_unavailable")}</p>
    {:else if stop === "last"}
      <p class="note">{t("wa_family_one_device")}</p>
    {:else}
      <p class="note">{t("wa_family_no_devices")}</p>
      {#if ondevices}
        <Button class="wide" onclick={ondevices}>{t("wa_family_open_devices")}</Button>
      {/if}
    {/if}
  {:else if offer}
    <p class="offer">
      {#if plan}{t("wa_family_no_places", { tariff: plan.tariff_title })}{/if}
      {t("wa_family_offer", {
        tariff: offer.tariff_title,
        places: familyPlaces(t, language, offer.seats),
        devices: familyDevices(t, language, offer.devices),
      })}
      {#if offer.person_limit}
        {t("wa_family_person_limit", { devices: familyDevices(t, language, offer.person_limit) })}
      {/if}
    </p>
    {#if !plan || canChangeTariff}
      <Button class="wide" onclick={plan ? onchangetariff : onbuy}
        >{t(plan ? "wa_family_change_tariff" : "wa_family_choose_plan")}</Button
      >
    {/if}
  {/if}
</Card>

<Card class="family-how">
  <h2>{t("wa_family_how")}</h2>
  <ol>
    {#each steps as { title, text }, index (index)}
      <li>
        <span aria-hidden="true">{index + 1}</span>
        <div><strong>{title}</strong><small>{text}</small></div>
      </li>
    {/each}
  </ol>
  <ul>
    {#each facts as { icon: Icon, text }, index (index)}
      <li><Icon size={18} aria-hidden="true" />{text}</li>
    {/each}
  </ul>
</Card>

<style>
  :global(.card.family-story),
  :global(.card.family-how) {
    display: grid;
    min-width: 0;
    gap: 16px;
  }
  :global(.card.family-story) {
    padding-block: 24px 16px;
  }
  .words {
    display: grid;
    gap: 8px;
    text-align: center;
  }
  h2,
  p {
    margin: 0;
  }
  h2 {
    font-size: 16px;
    font-weight: 700;
    line-height: 1.3;
  }
  .words h2 {
    font-size: 21px;
    text-wrap: balance;
  }
  .words p {
    color: var(--muted);
    line-height: 1.5;
    text-wrap: pretty;
  }
  .note,
  .offer {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
    text-align: center;
  }
  .offer {
    color: var(--text);
    font-size: 14px;
  }
  ol,
  ul {
    display: grid;
    margin: 0;
    padding: 0;
    gap: 14px;
    list-style: none;
  }
  ol > li {
    display: flex;
    min-width: 0;
    gap: 12px;
  }
  ol > li > span {
    display: grid;
    flex: none;
    width: 28px;
    height: 28px;
    place-items: center;
    border-radius: 999px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
    font-size: 14px;
    font-weight: 700;
  }
  ol > li > div {
    display: grid;
    min-width: 0;
    padding-top: 3px;
    gap: 2px;
  }
  small {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  ul {
    padding-top: 16px;
    gap: 10px;
    border-top: 1px solid var(--border);
  }
  ul > li {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    font-size: 14px;
    line-height: 1.4;
  }
  ul :global(svg) {
    flex: none;
    color: var(--accent);
  }
  /* A button as wide as the cabinet is hard to read as a button. */
  @media (min-width: 720px) {
    :global(.card.family-story > .wide) {
      width: min(360px, 100%);
      min-width: 240px;
      justify-self: center;
    }
  }
</style>
