<script lang="ts">
  import { onMount } from "svelte";
  import NotificationPreferenceSwitch from "$components/patterns/NotificationPreferenceSwitch.svelte";
  import HelpPopover from "$components/patterns/webapp/HelpPopover.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import type { ApiClient } from "$lib/webapp/publicApi.js";
  import type { Translate } from "$lib/webapp/types.js";

  let { api, t }: { api: ApiClient["api"]; t: Translate } = $props();
  let available = $state(false);
  let enabled = $state(false);
  let busy = $state(false);
  let error = $state(false);

  async function request(value?: boolean, signal?: AbortSignal) {
    busy = true;
    error = false;
    try {
      const response =
        value === undefined
          ? await api("/devices/cleanup", { signal })
          : await api("/devices/cleanup", {
              method: "PUT",
              body: JSON.stringify({ enabled: value }),
            });
      if (!response.ok) throw response;
      available = response.available;
      enabled = response.enabled;
    } catch {
      if (!signal?.aborted) error = true;
    } finally {
      busy = false;
    }
  }

  onMount(() => {
    const abort = new AbortController();
    void request(undefined, abort.signal);
    return () => abort.abort();
  });
</script>

{#if available || enabled || error}
  <Card class="security-card">
    <h2>{t("wa_device_cleanup_title")}</h2>
    <div class="cleanup-row">
      <div class="cleanup-copy">
        <div class="cleanup-label">
          <strong>{t("wa_device_cleanup_switch")}</strong>
          <HelpPopover
            label={t("wa_device_cleanup_help_label")}
            title={t("wa_device_cleanup_switch")}
            text={t("wa_device_cleanup_help")}
          />
        </div>
        <small>{t("wa_device_cleanup_description")}</small>
      </div>
      {#if available || enabled}
        <div class="cleanup-control">
          <NotificationPreferenceSwitch
            checked={enabled}
            disabled={busy}
            ariaLabel={t("wa_device_cleanup_switch")}
            onCheckedChange={(value) => void request(value)}
          />
        </div>
      {/if}
    </div>
    {#if error}
      <p role="alert">{t("wa_device_cleanup_error")}</p>
      <Button variant="secondary" onclick={() => void request()}>{t("wa_retry")}</Button>
    {/if}
  </Card>
{/if}

<style>
  h2 {
    margin: 0 0 12px;
    font-size: 1rem;
  }
  .cleanup-row {
    display: flex;
    align-items: stretch;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner, var(--role-radius-tile, var(--radius)));
  }
  .cleanup-copy {
    display: grid;
    flex: 1;
    gap: var(--role-space-1, 4px);
    padding: 13px 14px;
  }
  .cleanup-label {
    display: flex;
    align-items: center;
    gap: var(--role-space-1, 4px);
    min-width: 0;
  }
  .cleanup-copy small {
    color: var(--muted);
    line-height: 1.45;
  }
  .cleanup-control {
    display: grid;
    place-items: center;
    padding: 0 14px;
    border-inline-start: 1px solid var(--border);
  }
</style>
