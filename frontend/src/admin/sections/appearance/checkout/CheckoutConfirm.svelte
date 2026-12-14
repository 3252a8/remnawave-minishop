<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import type { Translate } from "$lib/webapp/types";

  // A question of the template editor with a way back and the step itself.
  let {
    at,
    open,
    title,
    text,
    back,
    action,
    danger = false,
    onclose,
    onconfirm,
  }: {
    at: Translate;
    open: boolean;
    title: string;
    text: string;
    back: string;
    action: string;
    danger?: boolean;
    onclose: () => void;
    onconfirm: () => void;
  } = $props();
</script>

<Dialog
  {open}
  portal
  {title}
  class="admin-dialog admin-dialog-compact"
  closeLabel={at("close")}
  {onclose}
>
  <p>{text}</p>
  {#snippet footer()}
    <div class="cb-confirm-actions">
      <AdminButton onclick={onclose}>{back}</AdminButton>
      <AdminButton variant={danger ? "danger" : "primary"} onclick={onconfirm}>{action}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.5;
  }
  .cb-confirm-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
