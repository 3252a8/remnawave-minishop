<script lang="ts">
  import { FactList } from "$components/patterns/webapp/index.js";
  import CheckoutArt from "../../parts/CheckoutArt.svelte";
  import { createCheckoutTone } from "../../parts/checkoutTone.svelte.js";
  import type { HomeViewProps } from "../homeViews.js";
  import { endFacts, givenFacts } from "./homeFacts.js";
  import { homeSays } from "./homeSays.js";
  import { homeTariffLook } from "./homeTariffLook.js";

  // The tariff's picture is the card, its name the print on it: under the picture's subject
  // on a phone, beside it where the card is wide.
  let props: HomeViewProps = $props();
  const { home, language, action, renew, tariffOrder } = $derived(props);
  const says = $derived(homeSays(props));
  const look = $derived(
    homeTariffLook(String(home.subscription?.tariff_key || ""), tariffOrder, { lang: language })
  );
  const tone = createCheckoutTone();
  const longest = $derived(Math.max(6, ...says.name.split(/[\s-]+/).map((part) => part.length)));
  const term = $derived(
    home.subscription.active && says.term?.word ? `${says.term.value} ${says.term.word}` : ""
  );
</script>

<div
  class={["home-print", { "is-off": !home.subscription.active }]}
  style:--letters={longest}
  {@attach tone.follow}
>
  <span class="home-print-picture" aria-hidden="true">
    <CheckoutArt picture={look.picture} tone={tone.value} />
  </span>
  <div class="home-print-words">
    <strong class="home-print-name">{says.name}</strong>
    <div class="home-print-foot">
      <div>
        <FactList
          class="home-end"
          items={term && says.end
            ? endFacts(says, `, ${says.until}`, term)
            : endFacts(says, term || says.end)}
        />
        {#if says.care.state === "none"}<span class="home-note">{says.end}</span>{/if}
        <FactList class="home-given" items={givenFacts(says, props)} />
      </div>
      {@render action(true)}
    </div>
  </div>
  {@render renew()}
</div>
