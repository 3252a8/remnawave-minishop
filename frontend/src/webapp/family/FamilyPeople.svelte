<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { ArrowRight, TriangleAlert, UserPlus } from "$components/ui/icons.js";
  import {
    connectedDevices,
    familyDevices,
    familyPlaces,
    familyShares,
    inviteStop,
    ownDevices,
    sentence,
    type FamilyExcess,
    type FamilyMember,
    type FamilyOffer,
    type FamilyPlan,
  } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyBar from "./FamilyBar.svelte";
  import FamilyFace from "./FamilyFace.svelte";

  // Who uses the subscription and with how many devices. After a move to a smaller tariff the
  // same list is where the extra people are removed, by a day the card above names.
  let {
    plan,
    active,
    offer,
    excess,
    members,
    stop,
    canChangeTariff = false,
    oninvite,
    onopen,
    onremove,
    onchangetariff,
    onbuy,
    date,
    language,
    t,
  }: {
    plan: FamilyPlan | null;
    /** The subscription works; without a plan its tariff is not in the shop any more. */
    active: boolean;
    offer: FamilyOffer | null;
    excess: FamilyExcess | null;
    members: readonly FamilyMember[];
    /** Why nobody else can be invited now. */
    stop: ReturnType<typeof inviteStop>;
    canChangeTariff?: boolean;
    oninvite: () => void;
    onopen: (member: FamilyMember) => void;
    onremove: (member: FamilyMember) => void;
    onchangetariff: () => void;
    onbuy: () => void;
    date: (value: string | null | undefined) => string;
    language: string;
    t: Translate;
  } = $props();

  const shares = $derived(plan ? familyShares(members) : []);
  const own = $derived(plan ? ownDevices(plan, shares) : 0);
  const parts = $derived([
    { name: t("wa_family_you"), count: own, index: 0 },
    ...shares.map((share, order) => ({ name: share.name, count: share.devices, index: order + 1 })),
  ]);

  /** Too many people: each row removes one. Too few devices: the row opens their number. */
  const removing = $derived(Boolean(excess?.people));
  /** What helps depends on what is too much: people, devices or both. */
  const untilKey = $derived.by(() => {
    if (!plan?.seats) return "wa_family_excess_nobody_until";
    if (!excess?.devices) return "wa_family_excess_people_until";
    return excess.people ? "wa_family_excess_until" : "wa_family_excess_devices_until";
  });

  function used(count: number | null | undefined, total: number): string {
    if (count === null || count === undefined) return sentence(familyDevices(t, language, total));
    return total
      ? t("wa_family_occupied", { used: count, total })
      : connectedDevices(t, language, count);
  }
  function detail(member: FamilyMember): string {
    if (!plan && !active) return t("wa_family_waits");
    if (member.closes_at) return t("wa_family_closes", { date: date(member.closes_at) });
    if (member.status === "invited")
      return t("wa_family_invited_until", { date: date(member.invite_expires_at) });
    return used(member.occupied, member.devices);
  }
</script>

{#if !plan && active}
  <Card class="family-note"><p>{t("wa_family_frozen")}</p></Card>
{:else if !plan}
  <Card class="family-note">
    <p>{t("wa_family_owner_ended")}</p>
    <Button class="wide" onclick={onbuy}>{t("wa_family_choose_plan")}</Button>
  </Card>
{:else if excess}
  <Card class="family-note is-warning">
    <div class="family-note-title" role="status">
      <TriangleAlert size={20} aria-hidden="true" />
      <strong>{t("wa_family_excess_title")}</strong>
    </div>
    <p>
      {#if excess.people}
        {t(plan.seats ? "wa_family_excess_people" : "wa_family_excess_nobody", {
          tariff: plan.tariff_title,
          places: familyPlaces(t, language, plan.seats),
        })}
      {/if}
      {#if excess.devices}
        {t("wa_family_excess_devices", { devices: familyDevices(t, language, excess.devices) })}
      {/if}
    </p>
    <p>
      {excess.until ? t(untilKey, { date: date(excess.until) }) : t("wa_family_excess_wait")}
    </p>
    {#if offer && canChangeTariff}
      <Button variant="secondary" class="wide" onclick={onchangetariff}
        >{t("wa_family_change_tariff")}</Button
      >
    {/if}
  </Card>
{/if}

<Card class="family-people">
  {#if plan?.capacity && !excess}<FamilyBar {parts} label={t("wa_family_devices_label")} />{/if}
  <ul>
    {#if plan}
      <li>
        <FamilyFace name={t("wa_family_you")} index={0} />
        <span>
          <strong>{t("wa_family_you")}</strong>
          <small>{used(plan.occupied, plan.capacity ? own : 0)}</small>
        </span>
      </li>
    {/if}
    {#each members as member, order (member.id)}
      <li>
        <button type="button" onclick={() => onopen(member)}>
          <FamilyFace name={member.name} index={order + 1} />
          <span>
            <strong>{member.name}</strong>
            <small class={{ "is-closing": member.closes_at }}>{detail(member)}</small>
          </span>
          {#if !removing}<ArrowRight size={17} aria-hidden="true" />{/if}
        </button>
        {#if removing}
          <Button
            variant="secondary"
            size="sm"
            aria-label={t("wa_family_remove_named", { name: member.name })}
            onclick={() => onremove(member)}>{t("wa_family_remove")}</Button
          >
        {/if}
      </li>
    {/each}
  </ul>
  {#if !stop}
    <Button class="wide" onclick={oninvite}>
      <UserPlus size={17} />
      {t("wa_family_invite_more")}
    </Button>
  {:else if stop === "answer" || stop === "devices" || stop === "last"}
    <p>
      {t(
        {
          answer: "wa_family_panel_unavailable",
          devices: "wa_family_no_devices",
          last: "wa_family_last_device",
        }[stop]
      )}
    </p>
  {:else if plan && stop === "places"}
    <div class="family-limit">
      <p>
        {t("wa_family_places", { places: familyPlaces(t, language, plan.seats) })}
        {#if offer}
          {t("wa_family_offer", {
            tariff: offer.tariff_title,
            places: familyPlaces(t, language, offer.seats),
            devices: familyDevices(t, language, offer.devices),
          })}
          {#if offer.person_limit}
            {t("wa_family_person_limit", {
              devices: familyDevices(t, language, offer.person_limit),
            })}
          {/if}
        {/if}
      </p>
      {#if offer && canChangeTariff}
        <Button variant="secondary" class="wide" onclick={onchangetariff}
          >{t("wa_family_change_tariff")}</Button
        >
      {/if}
    </div>
  {/if}
</Card>

<style>
  :global(.card.family-people),
  :global(.card.family-note),
  .family-limit {
    display: grid;
    min-width: 0;
    gap: 12px;
  }
  :global(.card.family-note.is-warning) {
    border-color: color-mix(in srgb, var(--warning) 55%, transparent);
  }
  .family-note-title {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .family-note-title :global(svg) {
    flex: none;
    color: var(--warning);
  }
  ul {
    display: grid;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    align-items: center;
    min-width: 0;
    min-height: 62px;
    gap: 12px;
  }
  li + li {
    border-top: 1px solid var(--border);
  }
  li > button {
    display: flex;
    flex: 1;
    align-items: center;
    min-width: 0;
    min-height: 62px;
    padding: 0;
    gap: 12px;
    border: 0;
    background: none;
    color: inherit;
    cursor: pointer;
    font: inherit;
    text-align: left;
  }
  li > button:focus-visible {
    border-radius: 8px;
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  button > span,
  li > span {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 2px;
  }
  strong {
    overflow-wrap: anywhere;
  }
  small,
  p {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  :global(.card.family-note) p {
    font-size: 14px;
  }
  .is-closing {
    color: var(--warning-text, var(--warning));
  }
  /* A button as wide as the cabinet is hard to read as a button. */
  @media (min-width: 720px) {
    :global(.card:is(.family-people, .family-note) > .wide),
    .family-limit > :global(.wide) {
      width: auto;
      min-width: 240px;
      justify-self: start;
    }
  }
</style>
