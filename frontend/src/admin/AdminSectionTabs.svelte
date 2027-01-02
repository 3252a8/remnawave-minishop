<script lang="ts">
  import { onMount, type Snippet } from "svelte";
  import { Tabs } from "$components/ui/primitives.js";
  import AdminExtensionPoint from "./sections/AdminExtensionPoint.svelte";
  import { adminExtensionRevision } from "./sections/extensionRegistry";
  import { selectExtensionTab } from "$lib/extensions/composition";

  import { ADMIN_SECTIONS, adminSectionTabsFor, siblingSectionsFor } from "./sections/registry";
  import { requiredFeatureForDescriptor } from "./sections/extensionTypes";
  import type { TranslateFn } from "./sections/user-detail/userDetailTypes";

  type Props = {
    sectionId: string;
    /** The open place inside the section: with another one the address is read again. */
    place?: readonly string[];
    currentLang: string;
    at: TranslateFn;
    availableFeatures: readonly string[];
    featuresResolved: boolean;
    routePrefix: string;
    onNavigateSection: (sectionId: string) => void;
    onOpenUserCard: (userId: number) => void;
    section: Snippet;
  };

  let {
    sectionId,
    place,
    currentLang,
    at,
    availableFeatures,
    featuresResolved,
    routePrefix,
    onNavigateSection,
    onOpenUserCard,
    section,
  }: Props = $props();

  const featureSet = $derived(new Set(availableFeatures));
  /** The section whose tabs these are: a page that stands as a tab shows its neighbours too. */
  const hostId = $derived(ADMIN_SECTIONS.find((item) => item.id === sectionId)?.tabOf ?? sectionId);
  const tabs = $derived.by(() => {
    void $adminExtensionRevision;
    return adminSectionTabsFor(hostId, featureSet);
  });
  const siblings = $derived(siblingSectionsFor(hostId, sectionId, featureSet));
  const sectionLabel = $derived.by(() => {
    const descriptor = ADMIN_SECTIONS.find((item) => item.id === hostId);
    return descriptor ? at(descriptor.titleI18nKey, {}, descriptor.fallbackTitle) : hostId;
  });

  // "" is the host section itself, which always stays the first tab.
  let search = $state(window.location.search);
  const SECTION_TAB = "section:";
  const activeTab = $derived(
    sectionId === hostId ? selectExtensionTab(tabs, search) : SECTION_TAB + sectionId
  );

  function selectTab(id: string) {
    if (id.startsWith(SECTION_TAB)) return onNavigateSection(id.slice(SECTION_TAB.length));
    const moved = sectionId !== hostId;
    if (moved) {
      onNavigateSection(hostId);
      if (!id) return;
    }
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("extensionTab", id);
    else url.searchParams.delete("extensionTab");
    // Opening the section has already made a step back in the history: one click makes one.
    window.history[moved ? "replaceState" : "pushState"](null, "", url);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  // An effect, not a value worked out of `place`: a section that fades away keeps its tab.
  $effect(() => {
    void place;
    search = window.location.search;
  });
  onMount(() => {
    const update = () => {
      search = window.location.search;
    };
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  });

  const activeDescriptor = $derived(tabs.find((tab) => tab.id === activeTab) ?? null);
</script>

<Tabs.Root value={activeTab} onValueChange={selectTab}>
  {#if tabs.length || siblings.length}
    <Tabs.List class="admin-tabs-list admin-section-tabs" aria-label={sectionLabel}>
      <Tabs.Trigger value="" class="admin-tabs-trigger">
        {sectionLabel}
      </Tabs.Trigger>
      {#each siblings as sibling (sibling.id)}
        <Tabs.Trigger value={SECTION_TAB + sibling.id} class="admin-tabs-trigger">
          {at(sibling.i18nKey, {}, sibling.fallbackLabel)}
        </Tabs.Trigger>
      {/each}
      {#each tabs as tab (tab.id)}
        <Tabs.Trigger value={tab.id} class="admin-tabs-trigger">
          {at(tab.i18nKey, {}, tab.fallbackLabel)}
        </Tabs.Trigger>
      {/each}
    </Tabs.List>
  {/if}

  {#if activeDescriptor}
    {const TabComponent = $derived(activeDescriptor.component)}
    {const requiredFeature = $derived(requiredFeatureForDescriptor(activeDescriptor))}
    <Tabs.Content value={activeDescriptor.id} class="admin-section-content">
      {#key `${activeDescriptor.id}:${activeDescriptor.runtimeDigest || ""}`}
        <TabComponent
          runtimeViewId={activeDescriptor.runtimeViewId}
          runtimeEntry={activeDescriptor.runtimeEntry}
          {at}
          {currentLang}
          context={{ sectionId, tabId: activeDescriptor.id }}
          {availableFeatures}
          {featuresResolved}
          {routePrefix}
          {onNavigateSection}
          {onOpenUserCard}
          featureAvailable={!requiredFeature || featureSet.has(requiredFeature)}
        />
      {/key}
    </Tabs.Content>
  {:else}
    <Tabs.Content value={activeTab} class="admin-section-content">
      <AdminExtensionPoint target={`admin.${sectionId}.content`}
        >{@render section()}</AdminExtensionPoint
      >
    </Tabs.Content>
  {/if}
</Tabs.Root>

<style>
  :global(.admin-section-content) {
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }

  :global(.admin-section-tabs) {
    margin-bottom: 14px;
  }
</style>
