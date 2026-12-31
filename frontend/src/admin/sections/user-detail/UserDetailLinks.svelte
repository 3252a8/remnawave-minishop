<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Copy } from "$components/ui/icons.js";
  import type { AdminUserDetail } from "$lib/admin/stores/usersStoreState";
  import type { TranslateFn, UsersStoreBridge } from "./userDetailTypes";
  let {
    at,
    usersStore,
    openedUserDetail,
  }: {
    at: TranslateFn;
    usersStore: UsersStoreBridge;
    openedUserDetail: AdminUserDetail;
  } = $props();

  type UserLink = { id: string; label: string; url: string; copied: string };
  const links = $derived.by((): UserLink[] => {
    const referralCopied = at("user_ref_link_copied", {}, "Referral link copied");
    const rows = [
      {
        id: "panel",
        label: at("user_label_remnawave_card", {}, "Remnawave user card"),
        url: openedUserDetail.panel_user_url,
        copied: at("user_panel_link_copied", {}, "Remnawave user card link copied"),
      },
      {
        id: "subscription",
        label: at("status_subscription", {}, "Subscription"),
        url: openedUserDetail.subscription_url,
        copied: at("user_sub_link_copied", {}, "Subscription link copied"),
      },
      {
        id: "install",
        label: at("user_label_install_share", {}, "Install guide"),
        url: openedUserDetail.install_share_url,
        copied: at("user_install_share_link_copied", {}, "Install guide link copied"),
      },
      {
        id: "referral-bot",
        label: at("user_label_ref_bot", {}, "Referral link (bot)"),
        url: openedUserDetail.referral?.bot_link,
        copied: referralCopied,
      },
      {
        id: "referral-web",
        label: at("user_label_ref_web", {}, "Referral link (web)"),
        url: openedUserDetail.referral?.webapp_link,
        copied: referralCopied,
      },
    ];
    return rows.flatMap((row) => (row.url ? [{ ...row, url: String(row.url) }] : []));
  });
</script>

{#if links.length}
  <section class="admin-user-links-panel">
    <div class="admin-subsection-title">{at("user_section_links", {}, "Links")}</div>
    <div class="admin-link-list">
      {#each links as link (link.id)}
        <div class="admin-link-row">
          <div class="admin-link-row-meta">
            <span class="admin-link-row-label">{link.label}</span>
            <a class="admin-link-row-url" href={link.url} target="_blank" rel="noopener noreferrer">
              {link.url}
            </a>
          </div>
          <AdminButton
            size="icon"
            variant="ghost"
            aria-label={`${at("user_copy_tooltip", {}, "Copy")}: ${link.label}`}
            title={at("user_copy_tooltip", {}, "Copy")}
            onclick={() => usersStore.copyToClipboard(link.url, link.copied)}
          >
            <Copy size={14} />
          </AdminButton>
        </div>
      {/each}
    </div>
  </section>
{/if}
