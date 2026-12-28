<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import { Plus } from "$components/ui/icons.js";
  import { shouldShowUserBalance } from "$lib/webapp/balanceUiPolicy.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { BalanceView, Translate, VoidAction } from "$lib/webapp/types.js";
  import { previewing } from "$lib/webapp/builderPreview.svelte";
  import PreviewExample from "../PreviewExample.svelte";
  import { fitWords } from "./fitWords.js";

  // The customer's balance as a figure; a tap tops it up. A block a theme shows only
  // when it lists it (homeComposition.ts).
  let {
    balance,
    openBalanceTopup,
    t,
  }: { balance: BalanceView; openBalanceTopup: VoidAction; t: Translate } = $props();
  const own = $derived(shouldShowUserBalance(balance));
  /** The theme editor shows the block of a shop without balances as an example. */
  const example = $derived(!own && previewing.on);
</script>

{#if own || example}
  <Card compact class="home-figure-card" data-part="home.balance">
    <button
      class="card-click-target"
      type="button"
      onclick={() => own && openBalanceTopup()}
      aria-label={t("wa_balance_topup_title")}
    ></button>
    <div class="home-figure" {@attach fitWords}>
      <div>
        <small
          >{t("wa_balance_title")}{#if example}<PreviewExample {t} />{/if}</small
        >
        <strong data-fit="line"
          >{formatMoney(example ? 240 : balance.amount, String(balance.currency || "RUB"))}</strong
        >
      </div>
      <!-- What the tap does: beside the amount, or under it in a narrow card; the whole card is
           the button. -->
      {#if balance.enabled}
        <span class="home-figure-side home-figure-action" aria-hidden="true">
          <Plus size={16} />{t("wa_balance_topup_short")}
        </span>
      {/if}
    </div>
  </Card>
{/if}
