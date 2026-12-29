<script lang="ts">
  import type { Translate } from "$lib/webapp/types";
  import IconPickerDialog from "../../settings/IconPickerDialog.svelte";

  // An icon of the shop's set for a place of the theme: the window the buttons of the menu
  // choose theirs in (sections/settings/MenuButtonsField.svelte).
  let {
    at,
    open,
    description,
    value,
    core,
    onclose,
    onselect,
  }: {
    at: Translate;
    open: boolean;
    description: string;
    /** The name of the icon chosen; "" for the core's own. */
    value: string;
    /** The core's own icon; "" where it draws none. */
    core: string;
    onclose: () => void;
    /** The name, or undefined for the core's own. */
    onselect: (name: string | undefined) => void;
  } = $props();

  const shown = $derived(value || core);
</script>

<IconPickerDialog
  {at}
  {open}
  {description}
  currentIconName={shown}
  currentIconLabel={shown || at("menu_buttons_icon_none")}
  isDefault={!value}
  onClose={onclose}
  onUseDefault={() => onselect(undefined)}
  onSelect={onselect}
/>
