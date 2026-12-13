<script lang="ts">
  import { AdminButton, AdminField } from "$components/patterns/admin/index.js";
  import { FileInput } from "$components/ui/index.js";
  import { getAdminApi } from "$lib/admin/context";
  import { unwrap } from "$lib/webapp/publicApi";
  import type { Translate } from "$lib/webapp/types";
  type Props = { at: Translate; logo: string; onselect: (value: string) => void };
  let { at, logo, onselect }: Props = $props();
  const api = getAdminApi();
  let busy = $state(false),
    failed = $state(false);
  async function upload(event: Event) {
    const field = event.currentTarget;
    if (!(field instanceof HTMLInputElement) || !field.files?.length || busy) return;
    const file = field.files[0];
    field.value = "";
    failed = false;
    if (file.size > 2 * 1024 * 1024) {
      failed = true;
      return;
    }
    busy = true;
    try {
      const data = new FormData();
      data.append("file", file);
      const result = unwrap(
        await api("/admin/appearance/payment-icon", { method: "POST" as const, body: data })
      );
      onselect(result.icon_url);
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
</script>

<div class="payment-images">
  {#if logo}<AdminButton variant="ghost" disabled={busy} onclick={() => onselect("provider-logo")}
      ><img src={logo} alt="" width="20" height="20" />{at("payment_icon_provider")}</AdminButton
    >{/if}
  <AdminField label={at("payment_icon_custom")}
    ><FileInput
      accept="image/png,image/jpeg,image/webp,image/svg+xml"
      disabled={busy}
      buttonLabel={at("payment_icon_file")}
      emptyLabel={at("payment_icon_hint")}
      onchange={upload}
    /></AdminField
  >
  {#if failed}<p class="upload-error" role="alert">{at("payment_icon_error")}</p>{/if}
</div>

<style>
  .payment-images {
    display: grid;
    justify-items: start;
    gap: 10px;
    min-width: 0;
  }
  .upload-error {
    margin: 0;
    color: var(--danger);
    font-size: 12px;
  }
</style>
