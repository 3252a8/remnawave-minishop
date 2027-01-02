<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";
  import { problemScreen } from "$lib/admin/settingsProblems";
  import { screensOfSettings } from "$lib/admin/settingPlaces.svelte";
  import type { SettingsScreenId } from "$lib/admin/settingsScreens";
  import type { ScreenState } from "$lib/admin/settingsStates";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { dynamicComponent } from "../../adminLazyComponents";
  import type { SettingsMenuGroup, SettingsMenuItem } from "../../settingsMenu";
  import { getSettingsPage } from "./settingsPage.svelte";

  // Every screen of the settings: what is on it and how things are there now. A problem comes
  // first, then a change that is not saved. Cards where the page is wide, rows on a phone.
  let {
    menu,
    stateOf,
    alerts,
    onopen,
  }: {
    menu: readonly SettingsMenuGroup[];
    stateOf: (screen: SettingsScreenId) => ScreenState;
    alerts: readonly HealthAlert[];
    onopen: (item: SettingsMenuItem) => void;
  } = $props();

  const { tools } = getSettingsPage();
  const at = $derived(tools.at);
  const changed = $derived(screensOfSettings(Object.keys(tools.store.settingsDirty)));

  type Line = { text: string; tone?: "error" | "warning" | "changed" };
  function lineOf(item: SettingsMenuItem): Line {
    if (!item.screen) return { text: "" };
    const problems = alerts.filter((alert) => problemScreen(alert) === item.screen);
    if (problems.length) {
      const error = problems.some((alert) => alert.severity === "error");
      return { text: at("settings_state_problem"), tone: error ? "error" : "warning" };
    }
    const state = stateOf(item.screen);
    if (changed.has(item.screen) && !state.tone)
      return { text: at("settings_state_changed"), tone: "changed" };
    return { text: state.line, tone: state.tone };
  }
</script>

<nav class="settings-screens" aria-label={at("settings_screens")}>
  {#each menu as group (group.id)}
    <section>
      <h3>{group.label}</h3>
      <div class="items">
        {#each group.items as item (item.key)}
          {const Icon = $derived(dynamicComponent(item.icon))}
          {const line = $derived(lineOf(item))}
          <button
            type="button"
            data-settings-item={item.screen ?? item.section?.id}
            onclick={() => onopen(item)}
          >
            <i aria-hidden="true"><Icon size={26} /></i>
            <span>
              <strong>{item.label}</strong>
              <small>{item.hint}</small>
              {#if line.text}<small class="state" data-tone={line.tone}>{line.text}</small>{/if}
            </span>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        {/each}
      </div>
    </section>
  {/each}
</nav>

<style>
  .settings-screens {
    container: settings-screens / inline-size;
    display: grid;
    gap: 20px;
    min-width: 0;
  }
  h3 {
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 650;
  }
  .items {
    display: grid;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-surface);
  }
  button {
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr) 16px;
    align-items: center;
    gap: 14px;
    width: 100%;
    min-height: 60px;
    padding: 10px 14px;
    border: 0;
    border-radius: 12px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  button + button {
    border-top: 1px solid var(--admin-border);
    border-top-left-radius: 0;
    border-top-right-radius: 0;
  }
  button:not(:last-child) {
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
  }
  button:hover {
    background: var(--admin-surface-2);
  }
  button:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -3px;
  }
  button > :global(svg) {
    color: var(--admin-muted);
  }
  i {
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
    border-radius: 13px;
    background: var(--admin-surface-2);
    color: var(--accent);
  }
  button:hover > i {
    background: color-mix(in srgb, var(--accent) 12%, var(--admin-surface-2));
  }
  span {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  strong {
    font-size: 14px;
    font-weight: 600;
  }
  small {
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.4;
  }
  .state {
    color: var(--admin-text);
    overflow-wrap: anywhere;
  }
  .state[data-tone="changed"] {
    color: color-mix(in srgb, var(--accent) 70%, var(--admin-text));
  }
  .state[data-tone="error"] {
    color: var(--danger-text, var(--danger));
  }
  .state[data-tone="warning"] {
    color: var(--warning-text);
  }
  @container settings-screens (max-width: 619px) {
    /* On a phone the row says what is on the screen, and how things are when that matters. */
    .state:not([data-tone]) {
      display: none;
    }
  }
  @container settings-screens (min-width: 620px) {
    .items {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      border: 0;
      background: transparent;
    }
    button,
    button + button,
    button:not(:last-child) {
      align-items: start;
      padding: 14px;
      border: 1px solid var(--admin-border);
      border-radius: 12px;
      background: var(--admin-surface);
    }
    button:hover {
      border-color: var(--admin-border-strong);
      background: var(--admin-surface-2);
    }
    button > :global(svg) {
      align-self: center;
    }
    .state {
      margin-top: 4px;
    }
  }
  /* A group has four screens at most: they make one row or two full ones. */
  @container settings-screens (min-width: 1040px) {
    .items {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }
</style>
