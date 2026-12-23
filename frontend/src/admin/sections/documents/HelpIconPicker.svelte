<script lang="ts">
  import * as UiIcons from "$components/ui/icons.js";
  import { DEFAULT_HELP_ICON } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { DynamicComponent } from "../../adminLazyComponents";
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

  let search = $state("");

  const iconNames = Object.keys(UiIcons)
    .filter((name) => /^[A-Z]/.test(name))
    .sort((left, right) => left.localeCompare(right));
  const found = $derived(
    iconNames.filter((name) => name.toLowerCase().includes(search.trim().toLowerCase()))
  );
  const iconComponent = (name: unknown) =>
    ((UiIcons as Record<string, unknown>)[String(name)] as DynamicComponent) ?? null;

  function close(name = icon) {
    icon = name;
    open = false;
    search = "";
    onclosed?.();
  }
</script>

<IconPickerDialog
  {at}
  {open}
  description={topic.trim() || at("help_topic_add")}
  bind:search
  options={found}
  currentIconName={icon}
  currentIconLabel={icon}
  isDefault={icon === DEFAULT_HELP_ICON}
  {iconComponent}
  onClose={() => close()}
  onUseDefault={() => close(DEFAULT_HELP_ICON)}
  onSelect={close}
/>
