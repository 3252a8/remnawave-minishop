<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { AdminButton, AdminField } from "$components/patterns/admin/index.js";
  import * as UiIcons from "$components/ui/icons.js";
  import {
    DEFAULT_HELP_ICON,
    helpTopicId,
    topicTitleTaken,
    type HelpTopic,
  } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { DynamicComponent } from "../../adminLazyComponents";
  import IconPickerDialog from "../settings/IconPickerDialog.svelte";

  let {
    at,
    open,
    topic = null,
    topics,
    saving = false,
    onclose,
    onsave,
  }: {
    at: Translate;
    open: boolean;
    /** The topic being changed; a new one without it. */
    topic?: HelpTopic | null;
    topics: HelpTopic[];
    saving?: boolean;
    onclose: () => void;
    onsave: (topic: HelpTopic) => void | Promise<void>;
  } = $props();

  let title = $state("");
  let icon = $state(DEFAULT_HELP_ICON);
  let error = $state("");
  let pickerOpen = $state(false);
  let iconSearch = $state("");

  const iconNames = Object.keys(UiIcons)
    .filter((name) => /^[A-Z]/.test(name))
    .sort((left, right) => left.localeCompare(right));
  const foundIcons = $derived(
    iconNames.filter((name) => name.toLowerCase().includes(iconSearch.trim().toLowerCase()))
  );
  const iconComponent = (name: unknown) =>
    ((UiIcons as Record<string, unknown>)[String(name)] as DynamicComponent) ?? null;
  const CurrentIcon = $derived(iconComponent(icon) ?? iconComponent(DEFAULT_HELP_ICON));

  $effect(() => {
    if (!open) return;
    title = topic?.title ?? "";
    icon = topic?.icon ?? DEFAULT_HELP_ICON;
    error = "";
    pickerOpen = false;
  });

  function save(event: SubmitEvent) {
    event.preventDefault();
    const name = title.trim();
    if (!name) error = at("help_topic_name_required");
    else if (topicTitleTaken(name, topics, topic?.id)) error = at("help_topic_name_taken");
    else void onsave({ id: topic?.id ?? helpTopicId(name, topics), title: name, icon });
  }
</script>

<Dialog
  open={open && !pickerOpen}
  title={topic ? at("help_topic_edit_title") : at("help_topic_add")}
  closeLabel={at("close", {}, "Close")}
  onclose={() => {
    if (!saving && !pickerOpen) onclose();
  }}
  class="admin-dialog admin-help-topic-dialog"
>
  <form class="help-topic-form" onsubmit={save}>
    <AdminField label={at("help_topic_name")}>
      <Input
        bind:value={title}
        maxlength={80}
        autocomplete="off"
        placeholder={at("help_topic_name_placeholder")}
      />
    </AdminField>
    <AdminField label={at("help_topic_icon")}>
      <AdminButton
        class="help-topic-icon-button"
        aria-label={at("help_topic_icon_change")}
        onclick={() => {
          iconSearch = "";
          pickerOpen = true;
        }}
      >
        <CurrentIcon size={18} />
        <span>{at("help_topic_icon_change")}</span>
      </AdminButton>
    </AdminField>
    <div class="admin-dialog-actions">
      {#if error}<p class="help-topic-error" role="alert">{error}</p>{/if}
      <AdminButton disabled={saving} onclick={onclose}>{at("cancel", {}, "Cancel")}</AdminButton>
      <AdminButton type="submit" variant="primary" disabled={saving}
        >{at("save", {}, "Save")}</AdminButton
      >
    </div>
  </form>
</Dialog>

<IconPickerDialog
  {at}
  open={open && pickerOpen}
  description={title.trim() || at("help_topic_add")}
  bind:search={iconSearch}
  options={foundIcons}
  currentIconName={icon}
  currentIconLabel={icon}
  isDefault={icon === DEFAULT_HELP_ICON}
  {iconComponent}
  onClose={() => (pickerOpen = false)}
  onUseDefault={() => {
    icon = DEFAULT_HELP_ICON;
    pickerOpen = false;
  }}
  onSelect={(name) => {
    icon = name;
    pickerOpen = false;
  }}
/>

<style>
  .help-topic-form {
    display: grid;
    gap: 16px;
  }
  .help-topic-form :global(.help-topic-icon-button) {
    justify-self: start;
  }
  .help-topic-error {
    flex: 1 1 auto;
    margin: 0;
    color: var(--danger);
  }
</style>
