<script lang="ts">
  import { tick, type Snippet } from "svelte";
  import { prefersReducedMotion } from "svelte/motion";
  import { fly } from "svelte/transition";
  import { ArrowLeft, Sliders, TriangleAlert, UserRound } from "$components/ui/icons.js";
  import { AdminBadge } from "$components/patterns/admin/index.js";
  import { getHealthStore, getSettingsStore } from "$lib/admin/context";
  import { screensOfSettings } from "$lib/admin/settingPlaces.svelte";
  import { concernsSettings, problemScreen } from "$lib/admin/settingsProblems";
  import { settingsScreenOfPath, type SettingsScreenId } from "$lib/admin/settingsScreens";
  import type { Translate } from "$lib/webapp/types";
  import { dynamicComponent } from "./adminLazyComponents";
  import type { AdminSectionDescriptor } from "./sections/registry";
  import type { SettingsMenuGroup, SettingsMenuItem } from "./settingsMenu";

  // The menu of the panel. Inside the settings the same column lists their screens, so there is
  // one menu on the page; the first line leads back to the sections and leaves the page open.
  let {
    at,
    active,
    inSettings,
    settingsPath,
    groups,
    menu,
    badges,
    onClose,
    onSetActive,
    onOpenSettingsPath,
    warmSectionComponent,
  }: {
    at: Translate;
    active: string;
    /** A screen of the settings is open, or a section that stands in their menu. */
    inSettings: boolean;
    settingsPath: string[];
    groups: {
      id: string;
      label: string;
      items: (AdminSectionDescriptor & { label: string })[];
    }[];
    menu: SettingsMenuGroup[];
    /** What waits for the owner in a section: unread tickets, requests of partners. */
    badges: Readonly<Record<string, number | null | undefined>>;
    onClose: () => void;
    onSetActive: (id: string) => void;
    onOpenSettingsPath: (path: string[]) => void;
    warmSectionComponent: (section: AdminSectionDescriptor) => void;
  } = $props();

  const store = getSettingsStore();
  const health = getHealthStore();
  const screen = $derived(active === "settings" ? settingsScreenOfPath(settingsPath) : undefined);
  /** A former address turns into the present one of the same screen: the page is not another. */
  const place = $derived(`${active}/${screen ?? settingsPath.join("/")}`);
  /** The sections were asked for over the menu of the settings: another page brings its own. */
  let sectionsAsked = $derived.by(() => {
    void place;
    return false;
  });
  const showsSettings = $derived(inSettings && !sectionsAsked);
  const changed = $derived(screensOfSettings(Object.keys(store.settingsDirty)));
  const settingsSection = $derived(
    groups.flatMap((group) => group.items).find((item) => item.id === "settings")
  );
  let nav = $state<HTMLElement | null>(null);

  function problemOf(id: SettingsScreenId | undefined): "error" | "warning" | undefined {
    const own = health.alerts.filter(
      (alert) => concernsSettings(alert) && id && problemScreen(alert) === id
    );
    if (!own.length) return undefined;
    return own.some((alert) => alert.severity === "error") ? "error" : "warning";
  }
  /** One menu takes the place of the other, and the focus goes to the open page in it. */
  async function turn(change: () => void): Promise<void> {
    const before = nav;
    change();
    await tick();
    if (nav === before) return;
    nav?.querySelector<HTMLElement>('[aria-current="page"]')?.focus({ preventScroll: true });
  }
  function openSection(id: string): void {
    void turn(() => {
      // The settings open with their overview, whatever screen of them stands beside.
      if (id === "settings" && inSettings) {
        sectionsAsked = false;
        onOpenSettingsPath([]);
      } else onSetActive(id);
    });
  }
  function openItem(item: SettingsMenuItem): void {
    if (item.section) onSetActive(item.section.id);
    else if (item.screen) onOpenSettingsPath([item.screen]);
  }
  const arrive = (from: number) => ({
    x: from,
    duration: prefersReducedMotion.current ? 0 : 160,
  });
  /** The open page stays in sight in a menu longer than the window. */
  const showCurrent = (node: HTMLElement) => {
    node.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest" });
  };
</script>

{#snippet line(
  icon: unknown,
  label: string,
  current: boolean,
  attributes: Record<string, string>,
  section: AdminSectionDescriptor | undefined,
  badge: Snippet | undefined,
  onselect: () => void
)}
  {const Icon = $derived(dynamicComponent(icon))}
  <button
    type="button"
    class={["admin-nav-item", { active: current }]}
    aria-current={current ? "page" : undefined}
    {...attributes}
    onfocus={() => section && warmSectionComponent(section)}
    onpointerenter={() => section && warmSectionComponent(section)}
    onclick={onselect}
  >
    <Icon size={16} />
    <span>{label}</span>
    <span class="admin-nav-badge">{@render badge?.()}</span>
  </button>
{/snippet}

<!-- The way to the cabinet stays in its place over both menus. -->
<button type="button" class="admin-nav-item" onclick={onClose}>
  <UserRound size={16} />
  <span>{at("user_cabinet")}</span>
</button>
{#if showsSettings}
  <div class="admin-nav-page" bind:this={nav} in:fly={arrive(14)} {@attach showCurrent}>
    <button
      type="button"
      class="admin-nav-item"
      data-admin-main-menu
      onclick={() => void turn(() => (sectionsAsked = true))}
    >
      <ArrowLeft size={16} />
      <span>{at("nav_main_menu")}</span>
    </button>
    {@render line(
      Sliders,
      at("settings_overview"),
      active === "settings" && !screen,
      { "data-settings-overview": "" },
      settingsSection,
      undefined,
      () => onOpenSettingsPath([])
    )}
    {#each menu as group (group.id)}
      <div class="admin-sidebar-section-label">{group.label}</div>
      <nav class="admin-nav" aria-label={group.label}>
        {#each group.items as item (item.key)}
          {#snippet mark()}
            {const problem = $derived(problemOf(item.screen))}
            {#if problem}
              <span
                class={["admin-nav-problem", { "is-error": problem === "error" }]}
                role="img"
                aria-label={at("settings_state_problem")}
                title={at("settings_state_problem")}><TriangleAlert size={15} /></span
              >
            {/if}
            {#if item.screen && changed.has(item.screen)}
              <span
                class="admin-nav-changed"
                role="img"
                aria-label={at("settings_state_changed")}
                title={at("settings_state_changed")}
              ></span>
            {/if}
          {/snippet}
          {@render line(
            item.icon,
            item.label,
            item.section ? active === item.section.id : screen === item.screen,
            item.section
              ? { "data-admin-section": item.section.id }
              : { "data-settings-item": item.screen ?? "" },
            item.section ?? settingsSection,
            mark,
            () => openItem(item)
          )}
        {/each}
      </nav>
    {/each}
  </div>
{:else}
  <div
    class="admin-nav-page"
    bind:this={nav}
    in:fly={arrive(inSettings ? -14 : 0)}
    {@attach showCurrent}
  >
    {#each groups as group (group.id)}
      <div class="admin-sidebar-section-label">{group.label}</div>
      <nav class="admin-nav" aria-label={group.label}>
        {#each group.items as item (item.id)}
          {#snippet count()}
            {#if badges[item.id]}
              <AdminBadge variant="danger">
                <span class="numeric-badge-value">{badges[item.id]}</span>
              </AdminBadge>
            {/if}
          {/snippet}
          {@render line(
            item.icon,
            item.label,
            active === item.id || (item.id === "settings" && inSettings),
            { "data-admin-section": item.id },
            item,
            count,
            () => openSection(item.id)
          )}
        {/each}
      </nav>
    {/each}
  </div>
{/if}
