<script lang="ts">
  import { getContext, onDestroy, type Snippet } from "svelte";
  import { innerWidth } from "svelte/reactivity/window";
  import { composeUi, matchesDeviceType, slotsOf } from "$lib/extensions/composition";
  import { isPluginBlock } from "$lib/theme/pluginBlocks";
  import {
    MAX_EXTENSION_RESERVE_MS,
    rememberSlots,
    rememberedSlots,
    type RememberedSlot,
    type SlotBox,
  } from "$lib/webapp/extensionSlotMemory";
  import { isBlockHidden } from "$lib/webapp/pluginBlocks.svelte";
  import { pluginPart } from "$lib/webapp/pluginParts";
  import { USER_COMPOSITION, type UserCompositionContext } from "./compositionContext";
  import UserExtensionSlot from "./UserExtensionSlot.svelte";

  let {
    target,
    standsFor = "",
    context = {},
    children,
  }: {
    target: string;
    /** The point this one is instead of in this view of the screen: what plugins put beside
        it stays, a replacement of the block does not. */
    standsFor?: string;
    context?: Record<string, unknown>;
    children?: Snippet;
  } = $props();
  const composition = getContext<UserCompositionContext | undefined>(USER_COMPOSITION);
  const items = $derived.by(() => {
    const slots = slotsOf(composition?.plugins || []).filter(
      (item) =>
        matchesDeviceType(item, context) &&
        !(item.target === "user.security.content" && item.placement === "replace")
    );
    if (!standsFor) return slots;
    // A plugin that has a view for this point too is drawn here once, by that view.
    const here = new Set(
      slots.filter((item) => item.target === target).map((item) => item.plugin.id)
    );
    return slots.map((item) =>
      item.target === standsFor && item.placement !== "replace" && !here.has(item.plugin.id)
        ? { ...item, target }
        : item
    );
  });
  const partOf = (item: { plugin: { id: string }; view: { view: string } }) =>
    pluginPart(item.plugin.id, item.view.view);
  // `target` is a point of the Core, or a block of a plugin in the theme's list: drawn
  // there once, by its view whose own point is on the screen now.
  const moved = $derived(isPluginBlock(target));
  const present = (name: string) =>
    [...(composition?.points ?? [])].some((point) => point.target === name);
  const content = $derived.by(() => {
    const placed = (item: (typeof items)[number]) => item.placement !== "replace";
    if (!moved)
      return composeUi(
        items.filter((item) => !placed(item) || !composition?.arranged.has(partOf(item))),
        target
      );
    const own = items.find(
      (item) => placed(item) && partOf(item) === target && present(item.target)
    );
    return composeUi(own ? [{ ...own, target, placement: "after" }] : [], target);
  });
  $effect.pre(() => {
    if (moved || !composition) return;
    const { points } = composition;
    // Its own mark: a theme changed at once draws the new point before the old one goes.
    const here = [target, standsFor].filter(Boolean).map((name) => ({ target: name }));
    for (const point of here) points.add(point);
    return () => {
      for (const point of here) points.delete(point);
    };
  });

  // Blocks of a screen-level point keep their place across starts
  // (extensionSlotMemory.ts). Points repeated per item, such as device cards,
  // pass an item context and are left to the plugins.
  const account = $derived(Object.keys(context).length ? "" : composition?.account || "");
  const width = $derived(innerWidth.current ?? 0);
  const scope = $derived(JSON.stringify([account, target, width]));
  // No place for a block the theme hides or moves: it is known before the plugin list.
  const remembered = $derived(
    rememberedSlots(account, target, width).filter(
      ({ id, view = "" }) =>
        moved ||
        !(
          isBlockHidden(id.split(":")[0], { target, view }) ||
          composition?.arranged.has(pluginPart(id.split(":")[0], view))
        )
    )
  );
  const reserveUntil = performance.now() + MAX_EXTENSION_RESERVE_MS;
  let reserving = $state(true);
  // Until the plugin list arrives the point shows the remembered places; Core
  // runs no plugin code before the list allows it.
  const placeholders = $derived(
    composition?.loading && !composition.confirmed && reserving ? remembered : []
  );
  const settled = new Map<string, SlotBox | null>();
  let measuredScope = "";

  function currentBoxes() {
    if (measuredScope !== scope) {
      measuredScope = scope;
      settled.clear();
    }
    return settled;
  }

  $effect(() => {
    if (!placeholders.length) return;
    const timer = setTimeout(
      () => (reserving = false),
      Math.max(0, reserveUntil - performance.now())
    );
    return () => clearTimeout(timer);
  });
  let writeTimer: ReturnType<typeof setTimeout> | undefined;

  function reserveFor(id: string): SlotBox | null {
    return remembered.find((slot) => slot.id === id) || null;
  }

  function write() {
    if (!account || !composition?.confirmed) return;
    const boxes = currentBoxes();
    const slots: RememberedSlot[] = [];
    for (const [items, after] of [
      [content.before, false],
      [content.after, true],
    ] as const) {
      for (const item of items) {
        // A block that has not settled yet keeps what it had last time.
        const box = boxes.has(item.id) ? boxes.get(item.id) : reserveFor(item.id);
        if (box) slots.push({ id: item.id, after, ...box, view: item.view.view });
      }
    }
    rememberSlots(account, target, width, slots);
  }

  function scheduleWrite() {
    clearTimeout(writeTimer);
    const scheduledScope = scope;
    writeTimer = setTimeout(() => {
      if (scope === scheduledScope) write();
    }, 300);
  }

  function settle(id: string, box: SlotBox | null) {
    currentBoxes().set(id, box);
    scheduleWrite();
  }

  // A plugin list without this point's blocks forgets them, so their places
  // do not reappear at every start.
  $effect(() => {
    if (!account || !composition?.confirmed) return;
    void content;
    scheduleWrite();
  });

  onDestroy(() => clearTimeout(writeTimer));
</script>

{#snippet reserved(slots: readonly RememberedSlot[])}
  <!-- An empty plugin section, so themes treat it like a block that has not drawn yet. -->
  {#each slots as slot (slot.id)}
    <section
      class="extension-content extension-slot-reserve"
      data-reserved=""
      aria-hidden="true"
      data-extension-slot={slot.id}
      style:height={`${slot.h}px`}
      style:margin-block={`${slot.mt} ${slot.mb}`}
    ></section>
  {/each}
{/snippet}

{#if composition}
  {@render reserved(placeholders.filter((slot) => !slot.after))}
  {#each content.before as item (`${item.id}:${item.plugin.digest}`)}
    <UserExtensionSlot
      plugin={item.plugin}
      view={item.view}
      {composition}
      {context}
      reserve={account ? reserveFor(item.id) : null}
      {reserveUntil}
      onsettle={account ? (box) => settle(item.id, box) : undefined}
    />
  {/each}
  {#if content.conflict}<p role="alert">{composition.t("wa_extension_conflict")}</p>{/if}
  {#if content.replacement}
    {#key `${content.replacement.id}:${content.replacement.plugin.digest}`}
      <UserExtensionSlot
        plugin={content.replacement.plugin}
        view={content.replacement.view}
        {composition}
        {context}
        {children}
      />
    {/key}
  {:else}{@render children?.()}{/if}
  {#each content.after as item (`${item.id}:${item.plugin.digest}`)}
    <UserExtensionSlot
      plugin={item.plugin}
      view={item.view}
      {composition}
      {context}
      reserve={account ? reserveFor(item.id) : null}
      {reserveUntil}
      onsettle={account ? (box) => settle(item.id, box) : undefined}
    />
  {/each}
  {@render reserved(placeholders.filter((slot) => slot.after))}
{:else}{@render children?.()}{/if}

<style>
  .extension-slot-reserve {
    display: block;
    pointer-events: none;
  }
</style>
