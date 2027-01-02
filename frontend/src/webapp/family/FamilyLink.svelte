<script lang="ts">
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import QrCodeTile from "$components/patterns/webapp/QrCodeTile.svelte";
  import Button from "$components/ui/button.svelte";
  import { Send } from "$components/ui/icons.js";
  import { copyTextToClipboard } from "$lib/webapp/clipboard.js";
  import type { FamilyMember } from "$lib/webapp/family.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // One link at a time: the code, the address and the message are of the same one. The link of
  // the site is first: it opens for anybody, the other one only for people with Telegram.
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

  const links = $derived(
    [
      { id: "web", url: member.url ?? "", label: t("wa_family_link_web") },
      { id: "telegram", url: member.telegram_url ?? "", label: t("wa_family_link_telegram") },
    ].filter(({ url }) => url)
  );
  let chosen = $state("web");
  let copied = $state("");
  const link = $derived(links.find(({ id }) => id === chosen) ?? links[0]);

  async function copy(value: string) {
    if (await copyTextToClipboard(value)) copied = value;
  }
  function send(url: string) {
    const text = encodeURIComponent(t("wa_family_share_text"));
    openLink(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${text}`);
  }
</script>

<div class="family-link">
  {#if links.length > 1}
    <div class="family-link-choice" role="group" aria-label={t("wa_family_link_choice")}>
      {#each links as { id, label } (id)}
        <Button
          variant={id === link?.id ? "secondary" : "ghost"}
          size="sm"
          aria-pressed={id === link?.id}
          onclick={() => (chosen = id)}>{label}</Button
        >
      {/each}
    </div>
  {/if}
  {#if link}
    <div class="family-qr"><QrCodeTile value={link.url} alt={t("wa_family_qr_alt")} /></div>
    <CopyLinkField
      value={link.url}
      copied={copied === link.url}
      copyLabel={t("wa_copy")}
      inputLabel={t("wa_family_link_label")}
      oncopy={copy}
    />
  {/if}
  <p>{t("wa_family_link_hint", { date: date(member.invite_expires_at) })}</p>
  {#if link}
    <Button class="wide" onclick={() => send(link.url)}>
      <Send size={17} />
      {t("wa_family_send_telegram")}
    </Button>
  {/if}
  <Button variant="ghost" class="wide family-danger" disabled={busy} onclick={oncancel}
    >{t("wa_family_cancel_invitation")}</Button
  >
</div>

<style>
  .family-link {
    display: grid;
    min-width: 0;
    gap: 14px;
  }
  .family-link-choice {
    display: grid;
    grid-auto-columns: minmax(0, 1fr);
    grid-auto-flow: column;
    gap: 6px;
  }
  p {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
  .family-qr {
    width: min(200px, 70%);
    margin: 0 auto;
  }
</style>
