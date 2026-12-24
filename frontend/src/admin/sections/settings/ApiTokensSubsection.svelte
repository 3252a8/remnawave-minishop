<script lang="ts">
  import SettingsDisclosureTrigger from "./SettingsDisclosureTrigger.svelte";
  import ApiTokenManagement from "./ApiTokenManagement.svelte";
  import { API_TOKENS_SETTINGS_SUBSECTION } from "$lib/admin/apiTokenApi";
  import { settingsSubsectionAnchorKey } from "$lib/admin/settingsSections";

  let {
    at,
    contentId,
    open,
    onToggle,
  }: {
    at: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    contentId: string;
    open: boolean;
    onToggle: () => void;
  } = $props();
</script>

<div class="admin-subsection-accordion">
  <section class="admin-settings-subsection">
    <SettingsDisclosureTrigger
      anchorKey={settingsSubsectionAnchorKey("general", API_TOKENS_SETTINGS_SUBSECTION)}
      {contentId}
      countLabel=""
      level="subsection"
      {onToggle}
      {open}
      title={at("api_tokens_title", {}, "API tokens and agents")}
    />
    {#if open}
      <div id={contentId} class="admin-accordion-content" data-state="open">
        <ApiTokenManagement {at} />
      </div>
    {/if}
  </section>
</div>
