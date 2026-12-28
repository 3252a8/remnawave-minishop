<script lang="ts">
  import { RefreshCw, TriangleAlert } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { getHealthStore } from "$lib/admin/context";
  import { problemTarget } from "$lib/admin/settingsProblems";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What the server found wrong in the settings: each line leads to where it is put right.
  let { alerts, onjump }: { alerts: readonly HealthAlert[]; onjump: (key: string) => void } =
    $props();

  const page = getSettingsPage();
  const health = getHealthStore();
  const at = $derived(page.tools.at);
  let open = $state(false);
  const errors = $derived(alerts.some((alert) => alert.severity === "error"));
  const text = (alert: HealthAlert) =>
    at(`health_${alert.message_key}`, alert.params || {}, alert.message_key);
</script>

{#if alerts.length}
  <Popover.Root bind:open>
    <Popover.Trigger
      class={["admin-btn admin-btn-md settings-problems-trigger", errors && "is-error"]
        .filter(Boolean)
        .join(" ")}
      data-settings-problems
      aria-label={at("settings_problems", { count: alerts.length })}
      ><TriangleAlert size={15} aria-hidden="true" />{alerts.length}</Popover.Trigger
    >
    <Popover.Portal>
      <Popover.Content
        class="settings-popover"
        side="bottom"
        align="start"
        sideOffset={8}
        aria-label={at("health_title", {}, "Configuration issues")}
      >
        <ul>
          {#each alerts as alert (alert.id)}
            {const target = $derived(problemTarget(alert))}
            <li data-severity={alert.severity}>
              {#if target}
                <button
                  type="button"
                  onclick={() => {
                    open = false;
                    if (target.setting) onjump(target.setting);
                    else page.openPath(target.path);
                  }}>{text(alert)}</button
                >
              {:else}<p>{text(alert)}</p>{/if}
            </li>
          {/each}
        </ul>
        <AdminButton
          size="sm"
          variant="ghost"
          disabled={health.healthLoading}
          onclick={() => void health.loadHealth({ refresh: true })}
          ><RefreshCw size={13} />{at("health_refresh", {}, "Check again")}</AdminButton
        >
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/if}
