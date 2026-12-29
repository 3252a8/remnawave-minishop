<script lang="ts">
  import { CircleQuestionMark } from "$components/ui/icons.js";
  import { iconByName } from "$components/ui/iconSet";

  // The owner picks the icon from the same set in the admin panel. A name this version
  // does not have still marks a topic, so the tiles keep their shape.
  let { icon, size = 20 }: { icon: string; size?: number } = $props();
  const Icon = $derived(iconByName(icon) ?? CircleQuestionMark);
</script>

<Icon {size} aria-hidden="true" />
