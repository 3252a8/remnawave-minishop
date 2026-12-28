<script lang="ts">
  import { DEFAULT_HELP_ICON } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import IconPickerDialog from "../settings/IconPickerDialog.svelte";

  // The icon of a topic. A window of its own: the one it is opened from steps aside.
  let {
    at,
    open = $bindable(false),
    icon = $bindable(DEFAULT_HELP_ICON),
    topic = "",
    onclosed,
  }: {
    at: Translate;
    open?: boolean;
    icon?: string;
    /** The topic's name, for the window's heading. */
    topic?: string;
    onclosed?: () => void;
  } = $props();

  function close(name = icon) {
    icon = name;
    open = false;
    onclosed?.();
  }
</script>

<IconPickerDialog
  {at}
  {open}
  description={topic.trim() || at("help_topic_add")}
  currentIconName={icon}
  currentIconLabel={icon}
  isDefault={icon === DEFAULT_HELP_ICON}
  onClose={() => close()}
  onUseDefault={() => close(DEFAULT_HELP_ICON)}
  onSelect={close}
/>
