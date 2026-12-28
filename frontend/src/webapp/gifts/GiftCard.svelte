<script lang="ts">
  import { CheckCircle2, Clock, Gift } from "$components/ui/icons.js";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import LinkQrDialog from "$components/patterns/webapp/LinkQrDialog.svelte";
  import type { GiftView } from "$lib/webapp/gifts.svelte.js";
  import type { Translate } from "$lib/webapp/types.js";
  let {
    gift,
    t,
    oncopy = () => {},
  }: { gift: GiftView; t: Translate; oncopy?: (link: string) => void } = $props();
  let qrLink = $state("");
  $effect(() => {
    if (qrLink && qrLink !== gift.link && qrLink !== gift.telegram_link) qrLink = "";
  });
</script>

<article class="gift-card" data-part-base="card">
  <div class="gift-card-heading">
    <div class="gift-icon"><Gift size={24} /></div>
    <div>
      <strong>{gift.tariff_title || t("wa_subscription_title")}</strong>
      <p>{t("wa_gift_days", { days: gift.duration_days })}</p>
    </div>
    <span class={["gift-status", { activated: gift.status === "activated" }]}
      >{#if gift.status === "activated"}<CheckCircle2 size={13} />{:else}<Clock size={13} />{/if}{t(
        `wa_gift_status_${gift.status}`
      )}</span
    >
  </div>
  <div class="gift-details">
    {#if gift.bonus_days}<span>{t("wa_gift_bonus_days", { days: gift.bonus_days })}</span>{/if}
    {#if gift.regular_bonus_gb}<span
        >{t("wa_gift_bonus_traffic", { gb: gift.regular_bonus_gb })}</span
      >{/if}
    {#if gift.premium_bonus_gb}<span
        >{t("wa_gift_bonus_premium_traffic", { gb: gift.premium_bonus_gb })}</span
      >{/if}
    {#if gift.devices != null}<span
        >{gift.devices > 0
          ? t("wa_gift_devices", { count: gift.devices })
          : t("wa_gift_devices_unlimited")}</span
      >{/if}
    {#if gift.regular_limit_gb != null}<span
        >{gift.regular_limit_gb === 0
          ? t("wa_gift_traffic_unlimited")
          : t("wa_gift_traffic", { gb: gift.regular_limit_gb })}</span
      >{/if}
    {#if gift.premium_unlimited}<span>{t("wa_gift_premium_unlimited")}</span
      >{:else if gift.premium_limit_gb != null}<span
        >{t("wa_gift_premium", { gb: gift.premium_limit_gb })}</span
      >{/if}
  </div>
  {#if gift.link || gift.telegram_link}
    {#each [{ value: gift.link, label: "wa_gift_link_webapp" }, { value: gift.telegram_link, label: "wa_gift_link_telegram" }] as link (link.label)}
      {#if link.value}
        <div class="gift-copy">
          <p class="gift-link-label">{t(link.label)}</p>
          <CopyLinkField
            value={link.value}
            inputLabel={t(link.label)}
            copyLabel={t("wa_copy")}
            qrLabel={t("wa_gift_qr_show")}
            onqr={(value) => (qrLink = value)}
            {oncopy}
          />
        </div>
      {/if}
    {/each}
    <p class="gift-hint">{t("wa_gift_link_private")}</p>
  {/if}
  {#if gift.activated_at}<p class="gift-hint">
      {t("wa_gift_activated_on", {
        date: new Intl.DateTimeFormat(t("wa_date_locale", {}, "en"), {
          dateStyle: "medium",
        }).format(new Date(gift.activated_at)),
      })}
    </p>{/if}
  {#if gift.recipient_email}<p class="gift-hint">
      {gift.recipient_email} <span class="meta-separator" aria-hidden="true"></span>
      {t(`wa_gift_delivery_${gift.delivery_status || "pending"}`)}
    </p>{/if}
</article>

<LinkQrDialog
  open={Boolean(qrLink)}
  link={qrLink}
  title={t("wa_gift_qr_title")}
  description={t("wa_gift_qr_description")}
  caption={gift.tariff_title || t("wa_subscription_title")}
  alt={t("wa_gift_qr_alt")}
  closeLabel={t("wa_close")}
  onclose={() => (qrLink = "")}
  {t}
/>

<style>
  .gift-card {
    min-width: 0;
    overflow-wrap: anywhere;
    border: 1px solid var(--border);
    border-radius: var(--radius-card);
    padding: var(--role-space-4, 16px);
    background: var(--role-surface-raised, var(--panel));
  }
  .gift-card-heading {
    display: flex;
    align-items: center;
    gap: var(--role-space-3, 12px);
  }
  .gift-card-heading > div:nth-child(2) {
    min-width: 0;
  }
  .gift-icon {
    color: var(--accent);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    border-radius: var(--radius-inner);
    padding: var(--role-space-3, 12px);
    display: flex;
  }
  strong {
    font-size: 16px;
  }
  p {
    margin: 5px 0 0;
    color: var(--muted);
    font-size: 13px;
  }
  .gift-status {
    margin-left: auto;
    display: flex;
    gap: 5px;
    align-items: center;
    font-size: 11px;
    font-weight: 600;
    border-radius: var(--radius-card);
    padding: 6px 9px;
    /* Waiting for the recipient: amber like other pending states, not the
       accent green that reads as success. */
    background: var(--warning-soft, color-mix(in srgb, var(--warning) 12%, transparent));
    color: var(--warning-text, var(--warning));
    white-space: nowrap;
  }
  .gift-status.activated {
    color: var(--success);
    background: color-mix(in srgb, var(--success) 10%, transparent);
  }
  .gift-details {
    display: flex;
    flex-wrap: wrap;
    gap: var(--role-space-2, 8px);
    margin-top: 16px;
    font-size: 12px;
    color: var(--muted);
  }
  .gift-details span {
    background: var(--surface-muted);
    padding: 6px 10px;
    border-radius: var(--radius-inner);
  }
  .gift-copy {
    min-width: 0;
    margin-top: 12px;
  }
  .gift-link-label {
    margin: 0 0 6px;
    font-size: 12px;
  }
  .gift-hint {
    font-size: 12px;
    line-height: 1.5;
    margin-top: 12px;
  }
  @media (max-width: 480px) {
    .gift-card {
      padding: var(--role-space-4, 16px);
    }
    .gift-card-heading {
      flex-wrap: wrap;
    }
    .gift-status {
      margin-left: 0;
    }
  }
</style>
