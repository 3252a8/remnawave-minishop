<script lang="ts">
  import { LinearProgress } from "$components/patterns/webapp/index.js";
  import type { HomeMeter } from "./homeSays.js";

  // A meter of a view: its name and figures on a line, the theme's bar under them.
  let { meter }: { meter: HomeMeter } = $props();
</script>

<div class={["home-meter", { "is-spent": meter.spent }]}>
  <div>
    <span>{meter.name}</span>
    <span class="home-meter-figure"><b>{meter.used}</b> {meter.of}</span>
  </div>
  <LinearProgress value={Math.round(meter.share * 100)} label={meter.name} />
</div>
