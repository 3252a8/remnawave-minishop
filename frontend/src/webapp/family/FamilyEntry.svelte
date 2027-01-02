<script lang="ts">
  import { onMount, untrack } from "svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import { ArrowRight, TriangleAlert, Users } from "$components/ui/icons.js";
  import { familyAvailable, familyDevices, familyState } from "$lib/webapp/family.svelte";
  import type { DeviceView, Translate } from "$lib/webapp/types.js";
  import FamilyFace from "./FamilyFace.svelte";

  // The way to sharing on the devices screen, and the devices people left behind when they
  // moved to accounts of their own.
  let {
    devices,
    ondisconnect,
    onopen,
    language,
    t,
  }: {
    devices: readonly DeviceView[];
    language: string;
    ondisconnect: (device: DeviceView) => void;
    /** The screen of sharing. */
    onopen: () => void;
    t: Translate;
  } = $props();

  onMount(() => {
    familyState.visits += 1;
  });
  // A device disconnected on this screen is free to give at once.
  let known = -1;
  $effect(() => {
    const count = devices.length;
    if (known >= 0 && count !== known && untrack(() => familyState.loaded))
      untrack(() => (familyState.visits += 1));
    known = count;
  });

  // After a smaller tariff the shop closes access of the extra people by itself on that day.
  const excess = $derived(familyState.plan ? familyState.excess : null);
  const line = $derived.by(() => {
    const { members, plan } = familyState;
    if (excess)
      return excess.until
        ? t(excess.people ? "wa_family_entry_excess" : "wa_family_entry_excess_devices", {
            date: new Intl.DateTimeFormat(language || undefined, {
              day: "numeric",
              month: "long",
            }).format(new Date(excess.until)),
          })
        : t("wa_family_excess_wait");
    if (!members.length)
      return t(
        plan && !plan.seats
          ? "wa_family_entry_offer"
          : plan?.capacity
            ? "wa_family_entry_hint"
            : "wa_family_entry_hint_unlimited"
      );
    const names = members.map((member) => member.name).join(", ");
    // Without a limit nothing is taken from the owner: only who uses it is told.
    if (!plan?.capacity) return names;
    // The devices given to others are missing from the limit above: here is where they are.
    return t("wa_family_entry_given", {
      devices: familyDevices(
        t,
        language,
        members.reduce((sum, member) => sum + member.devices, 0)
      ),
      names,
    });
  });
  const left = $derived(
    familyState.members.flatMap((member, order) => {
      const device = devices.find((item) => item.token && item.token === member.old_device?.token);
      return device ? [{ member, device, index: order + 1 }] : [];
    })
  );
  const KEPT_KEY = "minishop.familyKeptDevices";
  let kept = $state<number[]>(readKept());
  function readKept(): number[] {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(KEPT_KEY) || "[]");
      return Array.isArray(saved) ? saved.map(Number) : [];
    } catch {
      return [];
    }
  }
  function keep(id: number) {
    kept = [...kept, id].slice(-50);
    try {
      localStorage.setItem(KEPT_KEY, JSON.stringify(kept));
    } catch {
      /* Storage may be unavailable in private browsing. */
    }
  }
</script>

{#if familyAvailable()}
  <button
    type="button"
    class={["family-entry", { "has-excess": excess, "has-people": familyState.members.length }]}
    data-part="devices.family"
    onclick={onopen}
  >
    <span class="family-entry-icon" aria-hidden="true">
      {#if excess}<TriangleAlert size={20} />{:else}<Users size={20} />{/if}
    </span>
    <span class="family-entry-copy">
      <strong>{t(excess ? "wa_family_excess_title" : "wa_family_title")}</strong>
      <small>{line}</small>
    </span>
    <ArrowRight size={17} aria-hidden="true" />
  </button>
  {#each left.filter(({ member }) => !kept.includes(member.id)) as { member, device, index } (member.id)}
    <Card class="family-left">
      <div>
        <FamilyFace name={member.name} {index} />
        <span>
          <strong>{t("wa_family_joined", { name: member.name })}</strong>
          <small
            >{t(familyState.plan?.capacity ? "wa_family_old_device" : "wa_family_old_device_free", {
              device: device.display_name || member.old_device?.name || "",
            })}</small
          >
        </span>
      </div>
      <div class="family-left-actions">
        <Button onclick={() => ondisconnect(device)}>{t("wa_family_remove_old")}</Button>
        <Button variant="secondary" onclick={() => keep(member.id)}
          >{t("wa_family_keep_old")}</Button
        >
      </div>
    </Card>
  {/each}
{/if}

<style>
  .family-entry {
    display: grid;
    grid-template-columns: 36px minmax(0, 1fr) auto;
    align-items: center;
    width: 100%;
    min-height: 58px;
    padding: 10px 14px;
    gap: 12px;
    border: 1px solid var(--border);
    border-radius: var(--radius-card, 16px);
    background: var(--panel);
    color: inherit;
    cursor: pointer;
    font: inherit;
    text-align: left;
  }
  .family-entry:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .family-entry-icon {
    display: grid;
    width: 36px;
    height: 36px;
    place-items: center;
    border-radius: 10px;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    color: var(--accent);
  }
  .has-excess {
    border-color: color-mix(in srgb, var(--warning) 55%, transparent);
  }
  .has-excess .family-entry-icon {
    background: color-mix(in srgb, var(--warning) 14%, transparent);
    color: var(--warning);
  }
  :global(.card.family-left) strong {
    overflow-wrap: anywhere;
  }
  .family-entry-copy,
  :global(.card.family-left) > div > span {
    display: grid;
    min-width: 0;
    gap: 2px;
  }
  small {
    overflow: hidden;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.4;
  }
  /* Names may be many; an explanation is read whole. */
  .has-people:not(.has-excess) small {
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  :global(.card.family-left) {
    display: grid;
    gap: 14px;
  }
  :global(.card.family-left) > div {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  :global(.card.family-left) > .family-left-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
</style>
