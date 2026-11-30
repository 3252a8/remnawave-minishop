<script lang="ts">
  import BannerAppearanceFields from "./BannerAppearanceFields.svelte";
  import { parseMaintenanceAppearance, type BannerAppearance } from "$lib/webapp/bannerAppearance";
  import type { Translate } from "$lib/webapp/types";
  let {
    at,
    value,
    onchange,
  }: { at: Translate; value: unknown; onchange: (value: string) => void } = $props();
  const appearance = $derived(parseMaintenanceAppearance(value));
  function change(next: BannerAppearance) {
    onchange(
      JSON.stringify({
        tone: next.tone,
        color: next.color || null,
        icon: next.icon || null,
        icon_custom_emoji_id: next.customEmojiId || null,
      })
    );
  }
</script>

<BannerAppearanceFields {at} {...appearance} onchange={change} />
