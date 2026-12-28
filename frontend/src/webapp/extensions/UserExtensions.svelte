<script lang="ts">
  import { onMount, setContext, untrack, type Snippet } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { innerWidth } from "svelte/reactivity/window";
  import { Button } from "$components/ui/index.js";
  import { builtApiPath, unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import {
    createExtensionHost,
    extensionPath,
    type UserExtensionPlugin,
    type UserNavigationItem,
  } from "$lib/webapp/extensionHost";
  import { temporaryRuntimeFailure } from "$lib/webapp/extensionRuntime";
  import { composeUi, OLDER_POINTS, slotsOf } from "$lib/extensions/composition";
  import { arrangedPluginBlocks, shownPlugins } from "$lib/webapp/pluginBlocks.svelte";
  import { pruneExtensionStyles } from "$lib/webapp/extensionStyles";
  import { stripRoutePrefix } from "$lib/webapp/routes";
  import { prefetchedOr } from "$lib/webapp/startupPrefetch";
  import { USER_COMPOSITION, type UserCompositionContext } from "./compositionContext";
  import UserExtensionPoint from "./UserExtensionPoint.svelte";
  import UserExtensionSlot from "./UserExtensionSlot.svelte";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  let {
    client,
    userId,
    screen,
    language,
    t,
    routePrefix = "",
    context = {},
    children,
    navigation = $bindable<UserNavigationItem[]>([]),
    parentSection = $bindable(""),
    sections = $bindable<string[]>([]),
  }: {
    client?: ApiClient;
    userId: string;
    screen: string;
    language: string;
    t: Translate;
    routePrefix?: string;
    context?: Record<string, unknown>;
    children?: Snippet;
    navigation?: UserNavigationItem[];
    parentSection?: string;
    sections?: string[];
  } = $props();
  let plugins = $state<UserExtensionPlugin[]>([]);
  let loading = $state(true);
  let confirmed = $state(false);
  let pathname = $state(window.location.pathname);
  // Without the blocks the theme hides; the pages stay.
  const shown = $derived(shownPlugins(plugins));
  const points = new SvelteSet<{ readonly target: string }>();
  // Another plugin that replaces the whole screen leaves no list to draw the blocks in.
  const replaced = $derived(composeUi(slotsOf(shown), `user.${screen}.content`).replacement);
  const arranged = $derived(
    replaced ? new Set<string>() : arrangedPluginBlocks(screen, (innerWidth.current ?? 0) >= 1024)
  );
  const composition: UserCompositionContext = {
    points,
    get arranged() {
      return arranged;
    },
    get plugins() {
      return shown;
    },
    get client() {
      return client;
    },
    get t() {
      return t;
    },
    get language() {
      return language;
    },
    get routePrefix() {
      return routePrefix;
    },
    get context() {
      return context;
    },
    get account() {
      return userId;
    },
    get loading() {
      return loading;
    },
    get confirmed() {
      return confirmed;
    },
  };
  setContext(USER_COMPOSITION, composition);
  const pages = $derived(
    plugins.flatMap((plugin) =>
      (plugin.views || [])
        .filter((view) => view.target === "page")
        .map((view) => ({ plugin, view }))
    )
  );
  const sortedPages = $derived(
    [...pages].sort(
      (a, b) =>
        (a.view.order ?? 100) - (b.view.order ?? 100) ||
        `${a.plugin.id}:${a.view.id}`.localeCompare(`${b.plugin.id}:${b.view.id}`)
    )
  );
  const route = $derived(
    stripRoutePrefix(pathname, routePrefix).match(
      /^\/extensions\/([a-z][a-z0-9_-]{0,63})\/([a-z][a-z0-9-]{1,63})$/
    )
  );
  const selected = $derived(
    route ? pages.find(({ plugin, view }) => plugin.id === route[1] && view.id === route[2]) : null
  );
  const childPages = $derived(
    sortedPages.filter(({ view }) => view.parent === screen && view.navigation === "section")
  );
  const olderPoints = $derived(
    Object.keys(OLDER_POINTS).filter((target) => OLDER_POINTS[target] === screen)
  );
  function navigate(path: string) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  function backToSection() {
    if (client && selected?.view.parent)
      createExtensionHost(client, selected.plugin.id, t, routePrefix).navigateSection(
        selected.view.parent
      );
  }
  $effect(() => {
    parentSection = selected?.view.parent || "";
    sections = [
      ...new Set(
        shown
          .flatMap((plugin) =>
            (plugin.views || []).map(
              (view) =>
                view.parent || (view.target?.startsWith("user.") ? view.target.split(".")[1] : "")
            )
          )
          .filter(Boolean)
      ),
    ];
    navigation = sortedPages
      .filter(({ view }) => view.navigation !== "hidden" && view.navigation !== "section")
      .map(({ plugin, view }) => ({
        id: `${plugin.id}:${view.id}`,
        path: extensionPath(plugin.id, view.id, routePrefix),
        label: view.i18nKey ? t(view.i18nKey, {}, view.label) : view.label,
        icon: view.icon || "star",
      }));
  });
  // Keep the account's list between sections and revalidate it while visible.
  const REVALIDATE_AFTER_MS = 30_000;
  const REQUEST_TIMEOUT_MS = 10_000;
  let revalidateTimer: ReturnType<typeof setTimeout> | undefined;
  let request: AbortController | null = null;

  function setPlugins(next: UserExtensionPlugin[]) {
    if (JSON.stringify(next) !== JSON.stringify(plugins)) plugins = next;
    pruneExtensionStyles(next.flatMap((plugin) => plugin.styles || []));
  }

  function refreshRuntime(currentClient: ApiClient) {
    if (request || document.hidden) return;
    clearTimeout(revalidateTimer);
    const controller = new AbortController();
    request = controller;
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    void prefetchedOr("extensions-runtime", userId, controller.signal, () =>
      currentClient.api(builtApiPath<"/api/extensions/runtime">("/api/extensions/runtime"), {
        signal: controller.signal,
      })
    )
      .then((response) => {
        if (request === controller) {
          setPlugins(unwrap(response).plugins);
          confirmed = true;
        }
      })
      .catch((error: unknown) => {
        if (request === controller) {
          confirmed = false;
          if (!temporaryRuntimeFailure(error)) setPlugins([]);
        }
      })
      .finally(() => {
        clearTimeout(timeout);
        if (request !== controller) return;
        loading = false;
        request = null;
        revalidateTimer = setTimeout(
          () => refreshRuntime(currentClient),
          confirmed ? REVALIDATE_AFTER_MS : 10000
        );
      });
  }

  $effect(() => {
    const currentClient = client;
    void userId;
    void language;
    untrack(() => {
      confirmed = false;
      setPlugins([]);
      loading = Boolean(currentClient);
      if (currentClient) refreshRuntime(currentClient);
    });
    return () => {
      clearTimeout(revalidateTimer);
      const previousRequest = request;
      request = null;
      previousRequest?.abort();
      pruneExtensionStyles([]);
    };
  });
  onMount(() => {
    const update = () => {
      pathname = window.location.pathname;
    };
    const resume = () => {
      if (client) refreshRuntime(client);
    };
    window.addEventListener("popstate", update);
    document.addEventListener("visibilitychange", resume);
    return () => {
      window.removeEventListener("popstate", update);
      document.removeEventListener("visibilitychange", resume);
      navigation = [];
    };
  });
</script>

{#if screen === "extensions"}
  <main class="content with-nav">
    {#if loading}<p role="status">{t("wa_loading")}</p>
    {:else if selected}
      {#if selected.view.parent}
        <Button variant="outline" onclick={backToSection}
          >{t("wa_extension_back_to_section")}</Button
        >
      {/if}
      {#key `${selected.plugin.digest}:${selected.view.id}:${language}`}
        <UserExtensionSlot plugin={selected.plugin} view={selected.view} {composition} />
      {/key}
    {:else}<p role="alert">{t("wa_extension_unavailable")}</p>{/if}
  </main>
{:else}
  {#if childPages.length}
    <nav class="content extension-subsections" aria-label={t("wa_extension_subsections")}>
      {#each childPages as { plugin, view } (`${plugin.id}:${view.id}`)}
        <Button
          variant="outline"
          onclick={() => navigate(extensionPath(plugin.id, view.id, routePrefix))}
        >
          {view.i18nKey ? t(view.i18nKey, {}, view.label) : view.label}
        </Button>
      {/each}
    </nav>
  {/if}
  <UserExtensionPoint target={`user.${screen}.content`}>{@render children?.()}</UserExtensionPoint>
  <div class="content with-nav extension-cards">
    <UserExtensionPoint target={`user.${screen}.cards`} />
    {#each olderPoints as target (target)}<UserExtensionPoint {target} />{/each}
  </div>
{/if}

<style>
  .extension-subsections {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .extension-cards:not(:has(> *)) {
    display: none;
  }
  :global(.phone-screen:has(> .extension-cards > *) > main.content.with-nav) {
    padding-bottom: 0;
  }
</style>
