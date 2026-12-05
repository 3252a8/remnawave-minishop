<script lang="ts">
  import { onMount } from "svelte";
  import { AdminField, AdminFormGrid, AdminSelect } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { getBroadcastStore } from "$lib/admin/context";

  type Mode = "all" | "selected" | "invited";
  type Props = {
    at: TranslateFn;
    mode: Mode;
    targets: string[];
    allowInvitation?: boolean;
    disabled?: boolean;
    onmodechange: (mode: Mode) => void;
    ontargetschange: (targets: string[]) => void;
  };
  let {
    at,
    mode,
    targets,
    allowInvitation = false,
    disabled = false,
    onmodechange,
    ontargetschange,
  }: Props = $props();
  const broadcast = getBroadcastStore();
  onMount(() => {
    if (mode === "selected") void broadcast.loadCounts({ forSelection: true });
  });
  const modes = $derived([
    ...(allowInvitation ? [{ value: "invited", label: at("content_audience_invited") }] : []),
    { value: "all", label: at("content_audience_all") },
    { value: "selected", label: at("content_audience_selected") },
  ]);
  const audiences = $derived.by(() => {
    const options = broadcast.BROADCAST_TARGET_OPTIONS.filter(
      (option) => option.value !== "all"
    ).map((option) =>
      option.disabled && targets.includes(option.value)
        ? {
            ...option,
            disabled: false,
            locked: false,
            label: `${option.label} · ${at("content_audience_unavailable")}`,
          }
        : option
    );
    const known = new Set(options.map((option) => option.value));
    return [
      ...options,
      ...targets
        .filter((target) => !known.has(target))
        .map((value) => ({
          value,
          label: at(broadcast.broadcastCountsLoading ? "loading" : "content_audience_unavailable"),
        })),
    ];
  });
</script>

<AdminFormGrid>
  <AdminField label={at("content_audience_visibility")}>
    <AdminSelect
      value={mode}
      items={modes}
      ariaLabel={at("content_audience_visibility")}
      {disabled}
      onValueChange={(value) => {
        if (value === "all" || value === "selected" || value === "invited") onmodechange(value);
        if (value === "selected") void broadcast.loadCounts({ forSelection: true });
      }}
    />
  </AdminField>
  {#if mode === "selected"}
    <AdminField label={at("broadcast_label_audience")}>
      <AdminSelect
        multipleValues={targets}
        items={audiences}
        ariaLabel={at("broadcast_label_audience")}
        placeholder={at("broadcast_select_audiences")}
        {disabled}
        onOpen={() => void broadcast.loadCounts({ forSelection: true })}
        onMultipleValuesChange={(values) => {
          if (values.length <= 30) ontargetschange(values);
        }}
      />
    </AdminField>
  {/if}
</AdminFormGrid>
