<script lang="ts">
  // A soft light behind the window in the chosen tariff's colour. It is drawn under
  // everything and takes no place. The colour itself turns into the next one, from
  // whatever it is at that moment: two lights taking turns would go out between them.
  let { accent = "" }: { accent?: string } = $props();
</script>

<span class="co-backdrop" aria-hidden="true" style:--co-glow={accent || null}></span>
