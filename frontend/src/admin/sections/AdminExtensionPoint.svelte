<script lang="ts">
  import { getContext, type Snippet } from "svelte";
  import { composeUi } from "$lib/extensions/composition";
  import { ADMIN_UI_SLOTS, adminExtensionRevision } from "./extensionRegistry";
  import { isFeatureBoundDescriptorVisible, requiredFeatureForDescriptor } from "./extensionTypes";
  import { ADMIN_COMPOSITION, type AdminCompositionContext } from "./compositionContext";
  import AdminExtensionSlot from "./AdminExtensionSlot.svelte";
  import { loadSlotBadge, type SlotBadge } from "./pluginSlotBadge";

  type Launch = { icon?: unknown; badge: SlotBadge };

  let {
    target,
    context = {},
    children,
    launcher,
  }: {
    target: string;
    context?: Record<string, unknown>;
    children?: Snippet;
    /**
     * Render an entry point for available views without mounting a second instance.
     * With a single view it also gets that view's icon and attention badge.
     */
    launcher?: Snippet<[string | undefined, Launch]>;
  } = $props();
  const host = getContext<AdminCompositionContext | undefined>(ADMIN_COMPOSITION);
  const composition = $derived(
    host
      ? {
          ...host,
          context: { ...host.context, ...context, target },
        }
      : null
  );
  const content = $derived.by(() => {
    void $adminExtensionRevision;
    const features = new Set(host?.availableFeatures || []);
    return composeUi(
      ADMIN_UI_SLOTS.filter(
        (slot) =>
          isFeatureBoundDescriptorVisible(slot, features) &&
          (slot.placement !== "replace" ||
            (target !== "admin.plugins.content" &&
              target !== "admin.support.ticket.content" &&
              target !== "admin.users.detail.actions" &&
              (!requiredFeatureForDescriptor(slot) ||
                features.has(requiredFeatureForDescriptor(slot)))))
      ),
      target
    );
  });
  const launchViews = $derived(
    composition && launcher
      ? [...content.before, ...(content.replacement ? [content.replacement] : []), ...content.after]
      : []
  );
  let badge = $state<SlotBadge>(null);
  $effect(() => {
    const view = launchViews.length === 1 ? launchViews[0] : undefined;
    const props = composition;
    badge = null;
    if (!view?.runtimeEntry || !view.runtimeViewId || !props) return;
    let current = true;
    void loadSlotBadge(view.runtimeEntry, view.runtimeViewId, { ...props }).then((value) => {
      if (current) badge = value;
    });
    return () => {
      current = false;
    };
  });
</script>

{#if composition && launcher}
  {#if launchViews.length}
    {const single = $derived(launchViews.length === 1 ? launchViews[0] : undefined)}
    {@render launcher(
      single ? composition.at(single.i18nKey, {}, single.fallbackLabel) : undefined,
      {
        icon: single?.icon,
        badge,
      }
    )}
  {/if}
{:else if composition}
  {#each content.before as descriptor (`${descriptor.id}:${descriptor.runtimeDigest || ""}`)}
    <AdminExtensionSlot {descriptor} {composition} />
  {/each}
  {#if content.conflict}<p role="alert">{composition.at("plugin_view_conflict")}</p>{/if}
  {#if content.replacement}
    {#key `${content.replacement.id}:${content.replacement.runtimeDigest || ""}`}
      <AdminExtensionSlot descriptor={content.replacement} {composition} {children} />
    {/key}
  {:else}{@render children?.()}{/if}
  {#each content.after as descriptor (`${descriptor.id}:${descriptor.runtimeDigest || ""}`)}
    <AdminExtensionSlot {descriptor} {composition} />
  {/each}
{:else}{@render children?.()}{/if}
