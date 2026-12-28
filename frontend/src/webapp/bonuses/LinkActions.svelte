<script lang="ts">
  import LinkQrDialog from "$components/patterns/webapp/LinkQrDialog.svelte";
  import Button from "$components/ui/button.svelte";
  import { Copy, QrCode, Send, Share2 } from "$components/ui/icons.js";
  import { shareLink } from "$lib/webapp/shareLink";
  import type { CopyTextAction, Translate } from "$lib/webapp/types.js";

  // What is done with a link of «Bonuses»: sent, copied, shown as a code. A shop with two
  // links — of the site and of the bot — has the choice in the window of the code, where the
  // address stands too: on the card it would only be one more line.
  export type SharedLink = { id: string; url: string; label: string };
  let {
    links,
    about,
    send = false,
    copyText,
    onchoose = () => {},
    t,
  }: {
    /** The first is the one that is sent, until another is chosen. */
    links: readonly SharedLink[];
    about: "referral" | "gift";
    /** «Send» of a gift, «Share» of an invitation. */
    send?: boolean;
    copyText: CopyTextAction;
    /** The address chosen in the window: the card may show a code of its own. */
    onchoose?: (id: string) => void;
    t: Translate;
  } = $props();

  let chosen = $state("");
  let open = $state(false);
  const link = $derived(links.find(({ id }) => id === chosen) ?? links[0]);
  const copy = (url: string) => copyText(url, t("wa_link_copied"));
</script>

{#if link}
  <div class="link-actions" data-group="action">
    <Button data-webapp-action={`share-${about}-link`} onclick={() => shareLink(link.url, copy)}>
      {#if send}<Send size={17} />{:else}<Share2 size={17} />{/if}
      <span>{t(send ? "wa_gift_box_send" : "wa_referral_invite_share")}</span>
    </Button>
    <Button
      variant="secondary"
      size="icon"
      data-webapp-action={`copy-${about}-link`}
      aria-label={t("wa_referral_copy_link")}
      title={t("wa_referral_copy_link")}
      onclick={() => copy(link.url)}
    >
      <Copy size={17} />
    </Button>
    <Button
      variant="secondary"
      size="icon"
      data-webapp-action={`show-${about}-code`}
      aria-label={t(`wa_${about}_qr_show`)}
      title={t(`wa_${about}_qr_show`)}
      onclick={() => (open = true)}
    >
      <QrCode size={17} />
    </Button>
  </div>
  <LinkQrDialog
    {open}
    link={link.url}
    title={t(`wa_${about}_qr_title`)}
    description={t(`wa_${about}_qr_description`)}
    alt={t(`wa_${about}_qr_alt`)}
    closeLabel={t("wa_close")}
    onclose={() => (open = false)}
    {t}
  >
    {#snippet choice()}
      {#if links.length > 1}
        <div class="link-choice" role="group" aria-label={t("wa_referral_link_choice")}>
          {#each links as { id, label } (id)}
            <Button
              variant={id === link.id ? "secondary" : "ghost"}
              size="sm"
              aria-pressed={id === link.id}
              onclick={() => {
                chosen = id;
                onchoose(id);
              }}>{label}</Button
            >
          {/each}
        </div>
      {/if}
    {/snippet}
  </LinkQrDialog>
{:else}
  <p class="bonus-note" data-group="action">{t("wa_link_unavailable")}</p>
{/if}
