<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Checkbox from "$components/ui/checkbox.svelte";
  import Input from "$components/ui/input.svelte";
  import { Minus, Plus } from "$components/ui/icons.js";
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
    submitLabel: string;
    onsubmit: (value: FamilyFormValue) => void;
    extra?: Snippet;
    language: string;
    t: Translate;
  } = $props();

  let name = $state(untrack(() => member?.name ?? ""));
  let devices = $state(untrack(() => member?.devices ?? 1));
  let sharePremium = $state(untrack(() => member?.share_premium ?? false));

  // Devices in use are not taken away here. Whoever has more in use than given keeps the number.
  const least = $derived(member ? Math.min(member.devices, Math.max(1, member.occupied ?? 1)) : 1);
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
    if (!busy && name.trim()) onsubmit({ name: name.trim(), devices, share_premium: sharePremium });
  }}
>
  <label class="family-field">
    <span>{t("wa_family_name_label")}</span>
    <Input bind:value={name} maxlength={40} required autocomplete="off" />
  </label>
  <div class="family-count">
    <span id="family-devices-label">{t("wa_family_devices_label")}</span>
    <div role="group" aria-labelledby="family-devices-label">
      <Button
        type="button"
        variant="secondary"
        size="icon"
        aria-label={t("wa_family_fewer")}
        disabled={devices <= least}
        onclick={() => (devices -= 1)}><Minus size={18} /></Button
      >
      <output aria-live="polite">{devices}</output>
      <Button
        type="button"
        variant="secondary"
        size="icon"
        aria-label={t("wa_family_more")}
        disabled={devices >= most}
        onclick={() => (devices += 1)}><Plus size={18} /></Button
      >
    </div>
  </div>
  {#if plan.capacity}
    <div class="family-split">
      <FamilyBar {parts} label={t("wa_family_devices_label")} />
      <p>{t("wa_family_left_to_you", { devices: familyDevices(t, language, left) })}</p>
      {#if devices >= most}<p>{t("wa_family_no_more_devices")}</p>{/if}
    </div>
  {/if}
  {#if plan.premium_title}
    <label class="family-premium">
      <Checkbox bind:checked={sharePremium} />
      <span>
        <strong>{t("wa_family_premium", { title: plan.premium_title })}</strong>
        <small>{t("wa_family_premium_hint")}</small>
      </span>
    </label>
  {/if}
  <Button type="submit" class="wide" disabled={busy || !name.trim()}>{submitLabel}</Button>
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
  .family-premium {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    cursor: pointer;
  }
  .family-premium span {
    display: grid;
    gap: 2px;
  }
  .family-premium strong {
    font-size: 14px;
  }
  .family-premium small {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
