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
  let empty = $state(true);

  function isVisible(node: Node) {
    if (node instanceof Element) return !node.hasAttribute("hidden");
    return node.nodeType === Node.TEXT_NODE && Boolean(node.textContent?.trim());
  }

  function watchContent(section: HTMLElement) {
    const update = () => {
      const hasContent = Array.from(section.childNodes).some((node) => {
        if (node instanceof HTMLElement && node.classList.contains("plugin-host"))
          return !node.hidden && Array.from(node.childNodes).some(isVisible);
        return isVisible(node);
      });
      empty = !hasContent;
    };
    const observer = new MutationObserver(update);
    observer.observe(section, {
      childList: true,
      subtree: true,
      characterData: true,
      attributeFilter: ["hidden"],
    });
    update();
    return () => observer.disconnect();
  }
</script>

{#if composition.client}
  <section
    class="extension-content"
    hidden={empty}
    {@attach watchContent}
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
  .extension-content[hidden] {
    display: none;
  }
</style>
