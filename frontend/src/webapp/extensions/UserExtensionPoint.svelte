<script lang="ts">
  import { getContext, onDestroy, type Snippet } from "svelte";
  import { innerWidth } from "svelte/reactivity/window";
  import { composeUi, matchesDeviceType } from "$lib/extensions/composition";
  import {
    MAX_EXTENSION_RESERVE_MS,
    rememberSlots,
    rememberedSlots,
    type RememberedSlot,
    type SlotBox,
  } from "$lib/webapp/extensionSlotMemory";
  import { USER_COMPOSITION, type UserCompositionContext } from "./compositionContext";
  import UserExtensionSlot from "./UserExtensionSlot.svelte";

  let {
    target,
    context = {},
    children,
  }: { target: string; context?: Record<string, unknown>; children?: Snippet } = $props();
  const composition = getContext<UserCompositionContext | undefined>(USER_COMPOSITION);
  const content = $derived(
    composeUi(
      (composition?.plugins || []).flatMap((plugin) =>
        (plugin.views || [])
          .filter(
            (view) =>
              view.target !== "page" &&
              matchesDeviceType(view, context) &&
              !(view.target === "user.security.content" && view.placement === "replace")
          )
          .map((view) => ({ ...view, id: `${plugin.id}:${view.id}`, plugin, view }))
      ),
      target
    )
  );

  // Blocks of a screen-level point keep their place across starts
  // (extensionSlotMemory.ts). Points repeated per item, such as device cards,
  // pass an item context and are left to the plugins.
  const account = $derived(Object.keys(context).length ? "" : composition?.account || "");
  const width = $derived(innerWidth.current ?? 0);
  const scope = $derived(JSON.stringify([account, target, width]));
  const remembered = $derived(rememberedSlots(account, target, width));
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
        if (box) slots.push({ id: item.id, after, ...box });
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
