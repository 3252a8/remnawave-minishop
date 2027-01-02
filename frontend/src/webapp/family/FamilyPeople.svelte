<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import { ArrowRight, Link2, LogOut, Smartphone, UserPlus } from "$components/ui/icons.js";
  import {
    familyDevices,
    familyShares,
    ownDevices,
    type FamilyMember,
    type FamilyPlan,
  } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyBar from "./FamilyBar.svelte";
  import FamilyFace from "./FamilyFace.svelte";

  let {
    plan,
    members,
    canChangeTariff = false,
    oninvite,
    onopen,
    onchoose,
    onchangetariff,
    date,
    language,
    t,
  }: {
    plan: FamilyPlan | null;
    members: readonly FamilyMember[];
    canChangeTariff?: boolean;
    oninvite: () => void;
    onopen: (member: FamilyMember) => void;
    onchoose: () => void;
    onchangetariff: () => void;
    date: (value: string | null | undefined) => string;
    language: string;
    t: Translate;
  } = $props();

  const shares = $derived(plan ? familyShares(members) : []);
  const own = $derived(plan ? ownDevices(plan, shares) : 0);
  const parts = $derived([
    { name: t("wa_family_you"), count: own, index: 0 },
    ...shares.map((share, order) => ({
      name: share.name,
      count: share.devices,
      index: order + 1,
    })),
  ]);
  // Without an active plan there is nothing to choose from yet.
  const chooseUntil = $derived(
    plan ? members.find((member) => member.choose_until)?.choose_until : undefined
  );
  const placesLeft = $derived(plan ? plan.seats - members.length : 0);
  const canInvite = $derived(Boolean(plan && placesLeft > 0 && plan.devices_left > 0));

  const ownDetail = $derived.by(() => {
    if (!plan) return "";
    const used = plan.occupied;
    if (used === null || used === undefined)
      return plan.capacity ? familyDevices(t, language, own) : "";
    return plan.capacity
      ? t("wa_family_occupied", { used, total: own })
      : familyDevices(t, language, used);
  });

  function detail(member: FamilyMember): string {
    if (member.status === "invited")
      return t("wa_family_invited_until", { date: date(member.invite_expires_at) });
    return member.occupied === null || member.occupied === undefined
      ? familyDevices(t, language, member.devices)
      : t("wa_family_occupied", { used: member.occupied, total: member.devices });
  }
</script>

<div class="family-people">
  {#if chooseUntil}
    <div class="family-choose" role="status">
      <strong>{t("wa_family_choose_title")}</strong>
      <p>{t("wa_family_choose_hint", { date: date(chooseUntil) })}</p>
      <Button class="wide" onclick={onchoose}>{t("wa_family_choose_action")}</Button>
    </div>
  {/if}
  {#if members.length}
    {#if plan?.capacity}<FamilyBar {parts} label={t("wa_family_devices_label")} />{/if}
    <ul>
      {#if plan}
        <li>
          <FamilyFace name={t("wa_family_you")} index={0} />
          <span>
            <strong>{t("wa_family_you")}</strong>
            <small>{ownDetail}</small>
          </span>
        </li>
      {/if}
      {#each members as member, order (member.id)}
        <li>
          <button type="button" onclick={() => onopen(member)}>
            <FamilyFace name={member.name} index={order + 1} />
            <span><strong>{member.name}</strong><small>{detail(member)}</small></span>
            <ArrowRight size={17} aria-hidden="true" />
          </button>
        </li>
      {/each}
    </ul>
  {:else}
    <ul class="family-facts">
      <li><Link2 size={19} aria-hidden="true" />{t("wa_family_fact_link")}</li>
      <li><Smartphone size={19} aria-hidden="true" />{t("wa_family_fact_devices")}</li>
      <li><LogOut size={19} aria-hidden="true" />{t("wa_family_fact_close")}</li>
    </ul>
  {/if}
  {#if canInvite}
    <Button class="wide" onclick={oninvite}>
      <UserPlus size={17} />
      {t(members.length ? "wa_family_invite_more" : "wa_family_invite")}
    </Button>
  {/if}
  {#if plan && !chooseUntil && !canInvite}
    <div class="family-limit">
      <p>
        {#if placesLeft > 0}{t("wa_family_no_devices")}
        {:else if plan.seats}
          {t("wa_family_places", { tariff: plan.tariff_title, count: plan.seats })}
        {:else}
          {t("wa_family_no_places", { tariff: plan.tariff_title })}
        {/if}
      </p>
      {#if plan.bigger_tariff_title && placesLeft <= 0}
        <p>
          {t("wa_family_bigger_tariff", {
            tariff: plan.bigger_tariff_title,
            count: plan.bigger_tariff_seats ?? 0,
          })}
        </p>
        {#if canChangeTariff}
          <Button variant="secondary" class="wide" onclick={onchangetariff}
            >{t("wa_family_change_tariff")}</Button
          >
        {/if}
      {/if}
    </div>
  {/if}
</div>

<style>
  .family-people,
  .family-choose,
  .family-limit {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .family-choose,
  .family-limit {
    gap: 8px;
  }
  .family-choose {
    padding: 14px;
    border: 1px solid color-mix(in srgb, var(--warning) 55%, transparent);
    border-radius: var(--radius-inner, 12px);
  }
  .family-choose :global(.btn),
  .family-limit :global(.btn) {
    margin-top: 6px;
  }
  ul {
    display: grid;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  ul:not(.family-facts) > li + li {
    border-top: 1px solid var(--border);
  }
  li:not(:has(> button)),
  button {
    display: flex;
    align-items: center;
    width: 100%;
    min-height: 62px;
    gap: 12px;
  }
  button {
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    cursor: pointer;
    font: inherit;
    text-align: left;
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
  .family-facts {
    gap: 12px;
  }
  .family-facts > li {
    min-height: 0;
    align-items: flex-start;
    font-size: 15px;
    line-height: 1.4;
  }
  .family-facts :global(svg) {
    flex: none;
    color: var(--accent);
  }
</style>
