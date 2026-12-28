<script lang="ts">
  import * as UiIcons from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types";
  import type { ComponentType, SvelteComponent } from "svelte";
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

  type IconComponent = ComponentType<SvelteComponent<Record<string, unknown>>>;
  const icons = UiIcons as Record<string, unknown>;
  const names = Object.keys(icons)
    .filter((name) => /^[A-Z]/.test(name))
    .sort((a, b) => a.localeCompare(b));
  let search = $state("");
  const options = $derived(
    names.filter((name) => name.toLowerCase().includes(search.trim().toLowerCase()))
  );
  const shown = $derived(value || core);
</script>

<IconPickerDialog
  {at}
  {open}
  {description}
  bind:search
  {options}
  currentIconName={shown}
  currentIconLabel={shown || at("menu_buttons_icon_none")}
  isDefault={!value}
  iconComponent={(name) => (icons[String(name || "")] as IconComponent) || null}
  onClose={onclose}
  onUseDefault={() => onselect(undefined)}
  onSelect={onselect}
/>
