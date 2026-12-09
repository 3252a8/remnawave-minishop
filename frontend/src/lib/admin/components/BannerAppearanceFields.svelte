<script lang="ts">
  import { AdminButton, AdminField, AdminFormGrid, AdminSelect } from "$components/patterns/admin";
  import { ColorInput } from "$components/ui";
  import { RotateCcw, Sparkles } from "$components/ui/icons.js";
  import EmojiPicker from "$lib/telegramEmoji/EmojiPicker.svelte";
  import EmojiGlyph from "$lib/telegramEmoji/EmojiGlyph.svelte";
  import { buildTelegramEmojiMediaPath } from "$lib/telegramEmoji/paths";
  import type { BannerAppearance } from "$lib/webapp/bannerAppearance";
  import type { Translate } from "$lib/webapp/types";

  type Props = {
    at: Translate;
    tone: BannerAppearance["tone"];
    color?: string | null;
    icon?: string | null;
    customEmojiId?: string | null;
    onchange: (value: BannerAppearance) => void;
  };
  let { at, tone, color, icon, customEmojiId, onchange }: Props = $props();
  let picker = $state(false);
  const options = $derived([
    { value: "info", label: at("banners_info"), swatch: "#368bdc" },
    { value: "warning", label: at("banners_warning"), swatch: "#d99526" },
    { value: "danger", label: at("banners_danger"), swatch: "#da5861" },
    { value: "success", label: at("banners_success"), swatch: "#34946c" },
  ] as const);
  function update(change: Partial<BannerAppearance>) {
    onchange({
      tone,
      color: color || "",
      icon: icon || "",
      customEmojiId: customEmojiId || "",
      ...change,
    });
  }
</script>

<AdminFormGrid>
  <AdminField label={at("banners_tone")}>
    <AdminSelect
      value={tone}
      items={[...options]}
      ariaLabel={at("banners_tone")}
      onValueChange={(value) => {
        const selected = options.find((option) => option.value === value);
        if (selected) update({ tone: selected.value, color: "" });
      }}
    />
  </AdminField>
  <AdminField label={at("banner_color")}>
    <div class="appearance-field">
      <ColorInput
        value={color || options.find((item) => item.value === tone)?.swatch || "#368bdc"}
        ariaLabel={at("banner_color")}
        translate={at}
        oninput={(event) => update({ color: event.currentTarget.value })}
      />
      {#if color}<AdminButton
          variant="icon"
          size="icon"
          aria-label={at("banner_reset_color")}
          onclick={() => update({ color: "" })}><RotateCcw size={16} /></AdminButton
        >{/if}
    </div>
  </AdminField>
  <AdminField label={at("banner_icon")}>
    <div class="appearance-field">
      <AdminButton onclick={() => (picker = true)}>
        {#if icon || customEmojiId}<EmojiGlyph
            fallback={icon || "✨"}
            url={customEmojiId ? "/api" + buildTelegramEmojiMediaPath(customEmojiId) : null}
            size={18}
          />{:else}<Sparkles size={16} />{/if}
        {at(icon || customEmojiId ? "banner_change_icon" : "banner_choose_icon")}
      </AdminButton>
      {#if icon || customEmojiId}<AdminButton
          variant="icon"
          size="icon"
          aria-label={at("banner_reset_icon")}
          onclick={() => update({ icon: "", customEmojiId: "" })}
          ><RotateCcw size={16} /></AdminButton
        >{/if}
    </div>
  </AdminField>
</AdminFormGrid>
<EmojiPicker
  open={picker}
  onOpenChange={(value) => (picker = value)}
  {at}
  onSelect={(item) => {
    update({ icon: item.fallback, customEmojiId: item.id });
    picker = false;
  }}
/>

<style>
  .appearance-field {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    min-width: 0;
  }
</style>
