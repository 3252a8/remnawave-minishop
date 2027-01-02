<script lang="ts">
  import { ArrowRight, TriangleAlert } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { problemScreen, problemTarget } from "$lib/admin/settingsProblems";
  import type { SettingsScreenId } from "$lib/admin/settingsScreens";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { problemText } from "./problemText";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The list of screens says that a screen needs attention: on the screen itself this says why
  // and leads to the setting.
  let {
    screen,
    alerts,
    onjump,
  }: {
    screen: SettingsScreenId;
    alerts: readonly HealthAlert[];
    onjump: (key: string) => void;
  } = $props();

  const page = getSettingsPage();
  const at = $derived(page.tools.at);
  const own = $derived(alerts.filter((alert) => problemScreen(alert) === screen));
</script>

{#if own.length}
  <ul class="settings-screen-problems" data-settings-screen-problems>
    {#each own as alert (alert.id)}
      {const target = $derived(problemTarget(alert))}
      <li class="admin-settings-warning" data-severity={alert.severity}>
        <TriangleAlert size={18} aria-hidden="true" />
        <div class="admin-settings-warning-copy"><p>{problemText(alert, at)}</p></div>
        {#if target && (target.setting || target.path.length > 1)}
          <AdminButton
            class="admin-settings-warning-action"
            size="sm"
            onclick={() => (target.setting ? onjump(target.setting) : page.openPath(target.path))}
            >{at("settings_problem_show")}<ArrowRight size={14} aria-hidden="true" /></AdminButton
          >
        {/if}
      </li>
    {/each}
  </ul>
{/if}
