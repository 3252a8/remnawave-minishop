<script lang="ts">
  import { accentInk } from "../checkoutTariffs.js";

  // A tariff without a picture: rings of its colour around its first letter.
  // It fills the box of its parent, like the picture it stands for.
  let { name, accent = "" }: { name: string; accent?: string } = $props();

  // The name may start with an emoji or a quote: the first letter or digit says more.
  const letter = $derived(
    (/[\p{L}\p{N}]/u.exec(name)?.[0] || Array.from(name.trim())[0] || "").toUpperCase()
  );
</script>

<svg
  class="co-emblem"
  viewBox="0 0 220 236"
  aria-hidden="true"
  style:--co-emblem={accent || null}
  style:--co-emblem-ink={accentInk(accent) || null}
>
  <g>
    <circle cx="110" cy="122" r="98" stroke-width="1.5" opacity="0.28" />
    <circle cx="110" cy="122" r="78" stroke-width="2" opacity="0.5" />
    <circle cx="110" cy="122" r="58" stroke-width="3" opacity="0.9" />
  </g>
  <circle class="co-emblem-core" cx="110" cy="122" r="46" />
  <text x="110" y="141" text-anchor="middle">{letter}</text>
</svg>
