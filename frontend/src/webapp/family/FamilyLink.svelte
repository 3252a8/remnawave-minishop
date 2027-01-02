<script lang="ts">
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import QrCodeTile from "$components/patterns/webapp/QrCodeTile.svelte";
  import Button from "$components/ui/button.svelte";
  import { Send } from "$components/ui/icons.js";
  import { copyTextToClipboard } from "$lib/webapp/clipboard.js";
  import type { FamilyMember } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    member,
    busy = false,
    oncancel,
    openLink,
    date,
    t,
  }: {
    member: FamilyMember;
    busy?: boolean;
    oncancel: () => void;
    openLink: (url: string) => void;
    date: (value: string | null | undefined) => string;
    t: Translate;
  } = $props();

  let copied = $state("");
  const main = $derived(member.telegram_url || member.url || "");
  const shareUrl = $derived(
    `https://t.me/share/url?url=${encodeURIComponent(main)}&text=${encodeURIComponent(t("wa_family_share_text"))}`
  );
  async function copy(value: string) {
    if (await copyTextToClipboard(value)) copied = value;
  }
</script>

<div class="family-link">
  <p>{t("wa_family_link_hint", { date: date(member.invite_expires_at) })}</p>
  <div class="family-qr"><QrCodeTile value={main} alt={t("wa_family_qr_alt")} /></div>
  {#each [member.telegram_url, member.url] as link, order (order)}
    {#if link}
      <div class="family-address">
        <span>{t(order === 0 ? "wa_family_link_telegram" : "wa_family_link_web")}</span>
        <CopyLinkField
          value={link}
          copied={copied === link}
          copyLabel={t("wa_copy")}
          inputLabel={t(order === 0 ? "wa_family_link_telegram" : "wa_family_link_web")}
          oncopy={copy}
        />
      </div>
    {/if}
  {/each}
  {#if copied}<p role="status">{t("wa_link_copied")}</p>{/if}
  <Button class="wide" onclick={() => openLink(shareUrl)}>
    <Send size={17} />
    {t("wa_family_send_telegram")}
  </Button>
  <Button variant="ghost" class="wide family-danger" disabled={busy} onclick={oncancel}
    >{t("wa_family_cancel_invitation")}</Button
  >
</div>

<style>
  .family-link,
  .family-address {
    display: grid;
    min-width: 0;
    gap: 14px;
  }
  .family-address {
    gap: 6px;
  }
  p,
  .family-address > span {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .family-qr {
    width: min(210px, 70%);
    margin: 0 auto;
  }
</style>
