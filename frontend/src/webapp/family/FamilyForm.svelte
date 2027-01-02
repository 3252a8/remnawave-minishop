<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Checkbox from "$components/ui/checkbox.svelte";
  import Input from "$components/ui/input.svelte";
  import { Minus, Plus, Smartphone } from "$components/ui/icons.js";
  import {
    familyDevices,
    familyShares,
    maxDevicesFor,
    ownDevices,
    type FamilyMember,
    type FamilyPlan,
  } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";
  import { untrack, type Snippet } from "svelte";
  import FamilyBar from "./FamilyBar.svelte";

  export type FamilyFormValue = { name: string; devices: number; share_premium: boolean };

  // One form for a new person and for changing one: name, devices and premium servers.
  let {
    plan,
    members,
    member = null,
    busy = false,
    deviceName = "",
    submitLabel,
    onsubmit,
    extra,
    language,
    t,
  }: {
    plan: FamilyPlan;
    members: readonly FamilyMember[];
    member?: FamilyMember | null;
    busy?: boolean;
    /** The connected device the invitation was started from. */
    deviceName?: string;
    submitLabel: string;
    onsubmit: (value: FamilyFormValue) => void;
    extra?: Snippet;
    language: string;
    t: Translate;
  } = $props();

  let name = $state(untrack(() => member?.name ?? ""));
  /** The plan gives every person a number, or the owner decides whether there is one. */
  const numbered = $derived(Boolean(plan.capacity || plan.person_limit));
  let limited = $state(untrack(() => Boolean(numbered || member?.devices)));
  let chosen = $state(
    untrack(() => member?.devices || plan.person_limit || Math.max(1, member?.occupied ?? 1))
  );
  const devices = $derived(limited ? chosen : 0);
  let sharePremium = $state(untrack(() => member?.share_premium ?? false));

  const changed = $derived(
    !member ||
      name.trim() !== member.name ||
      devices !== member.devices ||
      sharePremium !== member.share_premium
  );
  const ready = $derived(!busy && Boolean(name.trim()) && changed);

  // Devices in use are not taken away here. Whoever has more in use than given keeps the number.
  const least = $derived(
    member ? Math.min(member.devices || plan.devices_left, Math.max(1, member.occupied ?? 1)) : 1
  );
  const most = $derived(Math.max(member?.devices ?? 1, maxDevicesFor(plan, member)));
  const index = $derived(
    member ? members.findIndex((item) => item.id === member.id) + 1 : members.length + 1
  );
  const shares = $derived([
    ...familyShares(members).map((share, order) => ({
      ...share,
      index: order + 1,
      devices: share.id === member?.id ? devices : share.devices,
    })),
    ...(member ? [] : [{ id: 0, name: name.trim() || t("wa_family_person"), devices, index }]),
  ]);
  const left = $derived(ownDevices(plan, shares));
  const parts = $derived([
    { name: t("wa_family_you"), count: left, index: 0 },
    ...shares.map((share) => ({ name: share.name, count: share.devices, index: share.index })),
  ]);
</script>

<form
  class="family-form"
  onsubmit={(event) => {
    event.preventDefault();
    if (ready) onsubmit({ name: name.trim(), devices, share_premium: sharePremium });
  }}
>
  {#if deviceName}
    <p class="family-device">
      <Smartphone size={19} aria-hidden="true" />
      <span>{t("wa_family_give_hint", { device: deviceName })}</span>
    </p>
  {/if}
  <label class="family-field">
    <span>{t("wa_family_name_label")}</span>
    <Input bind:value={name} maxlength={40} required autocomplete="off" />
  </label>
  {#if !numbered}
    <label class="family-check">
      <Checkbox bind:checked={limited} />
      <span>
        <strong>{t("wa_family_limit")}</strong>
        <small>{t("wa_family_limit_hint")}</small>
      </span>
    </label>
  {/if}
  {#if limited}
    <div class="family-count">
      <span id="family-devices-label">{t("wa_family_devices_label")}</span>
      <div role="group" aria-labelledby="family-devices-label">
        <Button
          type="button"
          variant="secondary"
          size="icon"
          aria-label={t("wa_family_fewer")}
          disabled={chosen <= least}
          onclick={() => (chosen -= 1)}><Minus size={18} /></Button
        >
        <output aria-live="polite">{chosen}</output>
        <Button
          type="button"
          variant="secondary"
          size="icon"
          aria-label={t("wa_family_more")}
          disabled={chosen >= most}
          onclick={() => (chosen += 1)}><Plus size={18} /></Button
        >
      </div>
    </div>
  {/if}
  {#if plan.person_limit}
    <p>
      {t("wa_family_person_limit", { devices: familyDevices(t, language, plan.person_limit) })}
    </p>
  {/if}
  {#if plan.capacity}
    <div class="family-split">
      <FamilyBar {parts} label={t("wa_family_devices_label")} />
      <p>{t("wa_family_left_to_you", { devices: familyDevices(t, language, left) })}</p>
      {#if devices >= most}<p>{t("wa_family_no_more_devices")}</p>{/if}
    </div>
  {/if}
  {#if plan.premium_title}
    <label class="family-check">
      <Checkbox bind:checked={sharePremium} />
      <span>
        <strong>{t("wa_family_premium", { title: plan.premium_title })}</strong>
        <small>{t("wa_family_premium_hint")}</small>
      </span>
    </label>
  {/if}
  {#if plan.shares_traffic}<p>{t("wa_family_fact_traffic")}</p>{/if}
  <Button type="submit" class="wide" disabled={!ready}>{submitLabel}</Button>
  {@render extra?.()}
</form>

<style>
  .family-form,
  .family-split,
  .family-field {
    display: grid;
    min-width: 0;
  }
  .family-form {
    gap: 18px;
  }
  .family-field {
    gap: 8px;
  }
  .family-field > span {
    color: var(--muted);
    font-size: 13px;
  }
  .family-count {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    font-weight: 600;
  }
  .family-count > div {
    display: flex;
    align-items: center;
  }
  output {
    min-width: 48px;
    font-size: 18px;
    font-variant-numeric: tabular-nums;
    text-align: center;
  }
  .family-split {
    gap: 8px;
  }
  p {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .family-device {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    overflow-wrap: anywhere;
  }
  .family-device :global(svg) {
    flex: none;
    color: var(--accent);
  }
  .family-check {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    cursor: pointer;
  }
  .family-check span {
    display: grid;
    gap: 2px;
  }
  .family-check strong {
    font-size: 14px;
  }
  .family-check small {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
