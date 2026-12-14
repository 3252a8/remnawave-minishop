<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import { AdminButton, AdminSettingCard } from "$components/patterns/admin/index.js";
  import { requestCheckoutEditor } from "$lib/admin/checkoutEditorRequest";
  import type { Translate } from "$lib/webapp/types";

  // The description and the payment method display moved into the checkout
  // template editor; this card opens it from their former place.
  let { at, onNavigateSection }: { at: Translate; onNavigateSection: (section: string) => void } =
    $props();

  function open() {
    requestCheckoutEditor();
    onNavigateSection("appearance");
  }
</script>

<AdminSettingCard
  title={at("checkout_layout_settings_link_title")}
  description={at("checkout_layout_settings_link_hint")}
>
  <AdminButton size="sm" variant="ghost" onclick={open}>
    {at("checkout_layout_settings_link_open")}
    <ArrowRight size={14} />
  </AdminButton>
</AdminSettingCard>
