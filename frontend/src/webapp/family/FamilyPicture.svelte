<script lang="ts">
  import { Smartphone } from "$components/ui/icons.js";
  import { familyColor } from "$lib/webapp/familyColors";
  import type { Translate } from "$lib/webapp/types.js";
  import FamilyFace from "./FamilyFace.svelte";

  // One subscription and the people on it, drawn with the numbers of the customer's tariff.
  let {
    capacity,
    personLimit = 0,
    seats,
    t,
  }: {
    /** Devices of the tariff; 0 when it has no limit. */
    capacity: number;
    /** The most one person can have on a tariff without a limit; 0 when it sets none. */
    personLimit?: number;
    seats: number;
    t: Translate;
  } = $props();

  /** More phones than this under one person are a number. */
  const ICONS = 3;
  const guests = $derived(
    Math.min(2, Math.max(1, seats), capacity ? Math.max(1, capacity - 1) : 2)
  );
  const people = $derived([
    { name: t("wa_family_you"), devices: capacity ? Math.max(1, capacity - guests) : 0 },
    ...[t("wa_family_example_first"), t("wa_family_example_second")]
      .slice(0, guests)
      .map((name) => ({ name, devices: capacity ? 1 : personLimit })),
  ]);
</script>

<figure class="family-picture" role="img" aria-label={t("wa_family_picture")}>
  <strong>{t("wa_family_picture_top")}</strong>
  <ul style:--people={people.length}>
    {#each people as { name, devices }, index (index)}
      <li style:--tone={familyColor(index)}>
        <FamilyFace {name} {index} size={52} />
        <b>{name}</b>
        <span class="phones">
          {#if !devices}<Smartphone size={18} /><small>{t("wa_family_picture_unlimited")}</small>
          {:else if devices > ICONS}<Smartphone size={18} /><small>×{devices}</small>
          {:else}{#each { length: devices }, phone (phone)}<Smartphone size={18} />{/each}{/if}
        </span>
      </li>
    {/each}
  </ul>
</figure>

<style>
  .family-picture {
    display: grid;
    justify-items: center;
    width: 100%;
    max-width: 340px;
    margin: 0 auto;
  }
  .family-picture > strong {
    position: relative;
    margin-bottom: 30px;
    padding: 8px 16px;
    border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
    border-radius: 999px;
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    font-size: 14px;
    line-height: 1.3;
    text-align: center;
  }
  /* From the subscription down to the line that joins the people. */
  .family-picture > strong::after {
    position: absolute;
    top: 100%;
    left: 50%;
    width: 2px;
    height: 16px;
    background: var(--border);
    content: "";
  }
  ul {
    display: grid;
    grid-template-columns: repeat(var(--people), minmax(0, 1fr));
    width: 100%;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    position: relative;
    display: grid;
    justify-items: center;
    min-width: 0;
    gap: 6px;
  }
  li::before {
    position: absolute;
    top: -14px;
    left: 50%;
    width: 2px;
    height: 14px;
    background: var(--border);
    content: "";
  }
  li::after {
    position: absolute;
    top: -14px;
    right: 0;
    left: 0;
    height: 2px;
    background: var(--border);
    content: "";
  }
  li:first-child::after {
    left: 50%;
  }
  li:last-child::after {
    right: 50%;
  }
  b {
    max-width: 100%;
    overflow-wrap: anywhere;
    font-size: 14px;
    font-weight: 600;
    text-align: center;
  }
  .phones {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: center;
    min-height: 20px;
    gap: 3px;
    color: var(--tone);
  }
  small {
    color: var(--muted);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
</style>
