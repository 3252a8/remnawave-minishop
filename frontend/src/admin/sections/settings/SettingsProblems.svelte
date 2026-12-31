<script lang="ts">
  import { RefreshCw, TriangleAlert } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { getHealthStore } from "$lib/admin/context";
  import { problemTarget } from "$lib/admin/settingsProblems";
  import type { HealthAlert } from "$lib/admin/stores/healthStore";
  import { problemText } from "./problemText";
  import { getSettingsPage } from "./settingsPage.svelte";
  import "../../changesPopover.css";

  // What the server found wrong in the settings: each line leads to where it is put right.
  let { alerts, onjump }: { alerts: readonly HealthAlert[]; onjump: (key: string) => void } =
    $props();

  const page = getSettingsPage();
  const health = getHealthStore();
  const at = $derived(page.tools.at);
  let open = $state(false);
  const errors = $derived(alerts.some((alert) => alert.severity === "error"));
</script>

{#if alerts.length}
  <Popover.Root bind:open>
    <Popover.Trigger
      class={["admin-btn admin-btn-md settings-problems-trigger", errors && "is-error"]
        .filter(Boolean)
        .join(" ")}
      data-settings-problems
      ><TriangleAlert size={15} aria-hidden="true" />{at("settings_problems", {
        count: alerts.length,
      })}</Popover.Trigger
    >
    <Popover.Portal>
      <Popover.Content
        class="settings-popover"
        side="bottom"
        align="start"
        sideOffset={8}
        collisionPadding={12}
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
                  }}>{problemText(alert, at)}</button
                >
              {:else}<p>{problemText(alert, at)}</p>{/if}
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
