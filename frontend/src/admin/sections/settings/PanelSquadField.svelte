<script lang="ts">
  import { onMount } from "svelte";
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import { getTariffsStore } from "$lib/admin/context";
  import { panelSquadOptions } from "../tariffs/tariffEditorTabUtils";

  type Props = {
    fieldKey: string;
    label: string;
    value: string;
    emptyLabel: string;
    onchange: (value: string) => void;
  };
  let { fieldKey, label, value, emptyLabel, onchange }: Props = $props();
  const tariffs = getTariffsStore();
  const multiple = $derived(fieldKey.endsWith("_UUIDS"));
  const external = $derived(fieldKey.includes("EXTERNAL"));
  const selected = $derived(
    value
      .split(",")
      .map((uuid) => uuid.trim())
      .filter(Boolean)
  );
  const options = $derived.by(() => {
    const items = panelSquadOptions(external ? tariffs.externalSquads : tariffs.panelSquads);
    for (const uuid of selected) {
      if (!items.some((item) => item.value === uuid)) items.push({ value: uuid, label: uuid });
    }
    return multiple ? items : [{ value: "none", label: emptyLabel }, ...items];
  });
  onMount(() => {
    void tariffs.loadPanelSquads();
  });
</script>

<AdminSelect
  ariaLabel={label}
  placeholder={emptyLabel}
  items={options}
  value={multiple ? "" : selected[0] || "none"}
  multipleValues={multiple ? selected : undefined}
  onMultipleValuesChange={(values) => onchange(values.join(","))}
  onValueChange={(uuid) => {
    if (!multiple) onchange(uuid === "none" ? "" : uuid);
  }}
/>
