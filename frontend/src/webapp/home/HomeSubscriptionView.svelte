<script lang="ts">
  import { fitWords } from "./fitWords.js";
  import { loadHomeView, type HomeSheetView, type HomeViewProps } from "./homeViews.js";

  // A view of the subscription with a sheet of its own: its code comes with it.
  let { view, ...props }: HomeViewProps & { view: HomeSheetView } = $props();
  const component = $derived(loadHomeView(view));
</script>

<div class="home-sub-view" data-view={view} data-care={props.care.state} {@attach fitWords}>
  {#await component then View}<View {...props} />{/await}
</div>
