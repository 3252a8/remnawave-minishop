<script lang="ts">
  import type { Snippet } from "svelte";
  import type { UserExtensionPlugin, UserExtensionView } from "$lib/webapp/extensionHost";
  import type { UserCompositionContext } from "./compositionContext";
  import UserPluginHost from "./UserPluginHost.svelte";

  let {
    plugin,
    view,
    composition,
    context = {},
    children,
  }: {
    plugin: UserExtensionPlugin;
    view: UserExtensionView;
    composition: UserCompositionContext;
    context?: Record<string, unknown>;
    children?: Snippet;
  } = $props();
  let status = $state<"loading" | "ready" | "failed">("loading");
</script>

{#if composition.client}
  <section
    class="extension-content"
    aria-label={view.i18nKey ? composition.t(view.i18nKey, {}, view.label) : view.label}
  >
    <UserPluginHost
      {plugin}
      {view}
      client={composition.client}
      t={composition.t}
      language={composition.language}
      routePrefix={composition.routePrefix}
      context={{
        ...composition.context,
        ...context,
        target: view.target,
        viewId: view.id,
        parent: view.parent,
      }}
      bind:status
    />
  </section>
{/if}
{#if status !== "ready"}{@render children?.()}{/if}

<style>
  .extension-content {
    display: grid;
    gap: 1rem;
    min-width: 0;
    margin-block: 1rem;
  }
  /* A view that has drawn nothing yet, or only hidden elements, takes no room:
     its margins used to leave a 2rem gap and a jump when the view filled in.
     Text drawn straight into the host keeps the slot (:empty sees text). */
  .extension-content:not(:has(> :global(:not(.plugin-host)))):has(> :global(.plugin-host:empty)),
  .extension-content:not(:has(> :global(:not(.plugin-host)))):has(
      > :global(.plugin-host) > :global([hidden])
    ):not(:has(> :global(.plugin-host) > :global(:not([hidden])))) {
    display: none;
  }
</style>
