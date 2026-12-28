<script lang="ts">
  import { onMount } from "svelte";
  import { FileText, Home, TriangleAlert } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import MarkdownArticle from "$components/patterns/webapp/MarkdownArticle.svelte";
  import {
    buildDocumentApiPath,
    buildInformationPageApiPath,
    documentHref,
    hasInformationPageMarkdown,
    publicInformationDocuments,
    sidebarInformationDocumentGroups,
    type InformationPageNavigationGroup,
  } from "$lib/webapp/informationPages.js";
  import { createApiClient, unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { createTelegramRuntime } from "$lib/webapp/telegramRuntime.js";
  import { backgroundFigures, backgroundMediaStyle } from "$lib/theme/background";
  import { syncThemeGoogleFonts, type ThemeEntry } from "$lib/webapp/themeStyle";
  import BackgroundFigures from "./BackgroundFigures.svelte";
  import { withRoutePrefix } from "$lib/webapp/routes.js";
  import {
    APP_SECTION_PATHS,
    TELEGRAM_WEBAPP_SCRIPT_URL,
    TELEGRAM_SDK_BOOT_TIMEOUT_MS,
    TELEGRAM_SDK_ACTION_TIMEOUT_MS,
    TELEGRAM_MINI_APP_AUTH_TIMEOUT_MS,
  } from "$lib/webapp/constants.js";

  const { api } = createApiClient();

  let {
    documentSlug = "",
    pagePath = "",
    request = api,
    routePrefix = "",
    shellStyle = "",
    shellThemeClass = "",
    shellToneClass = "theme-dark",
    themeCssHref = "",
    shellLookAttributes = {},
    lookStyleSheetHrefs = [],
    themeEntry = null,
    t,
  }: {
    documentSlug?: string;
    pagePath?: string;
    request?: ApiClient["api"];
    routePrefix?: string;
    shellStyle?: string;
    shellThemeClass?: string;
    shellToneClass?: string;
    themeCssHref?: string;
    /** `data-look-*`, `data-density`, … of a theme built from settings. */
    shellLookAttributes?: Record<string, string>;
    lookStyleSheetHrefs?: string[];
    /** The theme shown: its built-in pictures and Google fonts come after the first frame. */
    themeEntry?: Record<string, unknown> | null;
    t: Translate;
  } = $props();

  // The files of the built-in pictures are found by a module of their own, so the style the
  // page was mounted with has none of them yet (lib/appearance/art/themeArtLazy.ts).
  const pageStyle = $derived(
    [shellStyle, backgroundMediaStyle(themeEntry)].filter(Boolean).join(";")
  );
  // Only the fonts chosen by roles: nothing else of a theme changes this page.
  $effect(() => {
    if (themeEntry?.looks) syncThemeGoogleFonts({ looks: themeEntry.looks } as ThemeEntry);
  });

  let markdown = $state("");
  let loading = $state(true);
  let unavailable = $state(false);
  let navigationGroups = $state<InformationPageNavigationGroup[]>([]);
  let documentTitle = $state("");
  const currentHref = $derived(documentSlug ? documentHref(documentSlug) : pagePath);
  const heading = $derived(
    documentTitle || (documentSlug ? t("wa_information_page_title", {}, "Information") : pagePath)
  );

  onMount(() => {
    let mounted = true;
    const telegramRuntime = createTelegramRuntime({
      scriptUrl: TELEGRAM_WEBAPP_SCRIPT_URL,
      bootTimeoutMs: TELEGRAM_SDK_BOOT_TIMEOUT_MS,
      actionTimeoutMs: TELEGRAM_SDK_ACTION_TIMEOUT_MS,
      miniAppAuthTimeoutMs: TELEGRAM_MINI_APP_AUTH_TIMEOUT_MS,
    });
    telegramRuntime.prepareMiniApp();
    if (telegramRuntime.hasLaunchParams()) {
      void telegramRuntime.load().catch(() => {
        // Public documents remain readable if SDK loading or native setup fails.
      });
    }
    const loadPage = async (): Promise<{ markdown: string; title: string } | null> => {
      try {
        if (documentSlug) {
          const document = unwrap(await request(buildDocumentApiPath(documentSlug)));
          return { markdown: document.markdown, title: document.title };
        }
      } catch {
        // A managed document may share a route with a legacy file-backed page.
        // The backend resolves documents first; retain the legacy page as fallback.
      }
      if (!pagePath) return null;
      try {
        const page = unwrap(await request(buildInformationPageApiPath(pagePath)));
        return { markdown: page.markdown, title: "" };
      } catch {
        return null;
      }
    };

    const loadDocuments = async () => {
      try {
        return publicInformationDocuments(unwrap(await request("/documents")));
      } catch {
        return [];
      }
    };

    void (async () => {
      const [currentPage, documents] = await Promise.all([loadPage(), loadDocuments()]);
      if (!mounted) return;

      if (currentPage && hasInformationPageMarkdown(currentPage.markdown)) {
        markdown = currentPage.markdown;
      } else unavailable = true;
      navigationGroups = sidebarInformationDocumentGroups(documents);
      documentTitle =
        currentPage?.title ||
        documents.find((document) => document.slug === documentSlug)?.title ||
        "";
      loading = false;
    })();

    return () => {
      mounted = false;
      telegramRuntime.destroy();
    };
  });
</script>

<svelte:head>
  {#if themeCssHref}<link rel="stylesheet" href={themeCssHref} />{/if}
  {#each lookStyleSheetHrefs as href (href)}<link rel="stylesheet" {href} />{/each}
</svelte:head>

<div
  class="app-shell {shellToneClass} {shellThemeClass}"
  data-part="shell"
  {...shellLookAttributes}
  style={pageStyle}
>
  <BackgroundFigures
    figures={backgroundFigures(themeEntry)}
    tone={shellToneClass === "theme-light" ? "light" : "dark"}
  />
  <main class="information-page content">
    <div class="information-page-topbar">
      <Button
        href={withRoutePrefix(APP_SECTION_PATHS.home, routePrefix)}
        variant="secondary"
        size="icon"
        aria-label={t("wa_nav_home", {}, "Home")}
        title={t("wa_nav_home", {}, "Home")}
      >
        <Home size={20} />
      </Button>
      <div>
        <h1>{heading}</h1>
        <p>{currentHref}</p>
      </div>
    </div>

    <div
      class={[
        "information-page-layout",
        { "information-page-layout--with-sidebar": navigationGroups.length > 0 },
      ]}
    >
      {#if navigationGroups.length > 0}
        <aside class="information-page-sidebar">
          <Card class="information-page-navigation">
            <h2>{t("wa_information_page_navigation", {}, "Documents")}</h2>
            <nav aria-label={t("wa_information_page_navigation", {}, "Documents")}>
              {#each navigationGroups as group (group.title)}
                {#if group.title}<h3>{group.title}</h3>{/if}
                <div class="information-page-navigation-group">
                  {#each group.documents as document (document.slug)}
                    <Button
                      href={`${routePrefix}${documentHref(document.slug)}`}
                      variant={documentSlug === document.slug ? "secondary" : "ghost"}
                      class="information-page-navigation-link"
                      aria-current={documentSlug === document.slug ? "page" : undefined}
                    >
                      <FileText size={18} />
                      <span>{document.title}</span>
                    </Button>
                  {/each}
                </div>
              {/each}
            </nav>
          </Card>
        </aside>
      {/if}

      <div class="information-page-content">
        {#if loading}
          <Card class="information-page-message" aria-label={t("wa_loading", {}, "Loading")}>
            <span class="information-page-skeleton"></span>
            <span class="information-page-skeleton"></span>
            <span class="information-page-skeleton information-page-skeleton--short"></span>
          </Card>
        {:else if unavailable}
          <Card class="information-page-message information-page-message--error">
            <TriangleAlert size={25} />
            <strong>{t("wa_information_page_unavailable_title", {}, "Page unavailable")}</strong>
            <p>
              {t(
                "wa_information_page_unavailable_description",
                {},
                "This page could not be loaded."
              )}
            </p>
          </Card>
        {:else}
          <Card class="information-page-card">
            <MarkdownArticle {markdown} />
          </Card>
        {/if}
      </div>
    </div>
  </main>
</div>

<style>
  .information-page {
    box-sizing: border-box;
    width: min(100%, 1264px);
    min-height: 100dvh;
    margin: 0 auto;
    padding: max(18px, var(--content-safe-area-top)) max(16px, var(--safe-inline))
      max(28px, var(--content-safe-area-bottom)) max(16px, var(--safe-inline));
    align-content: start;
    gap: clamp(18px, 2.5vw, 28px);
  }
  .information-page-topbar {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .information-page-topbar h1,
  .information-page-topbar p {
    margin: 0;
  }
  .information-page-topbar h1 {
    font-size: clamp(1.1rem, 2vw, 1.3rem);
    line-height: 1.2;
  }
  .information-page-topbar p {
    margin-top: 3px;
    color: var(--muted);
    font-size: 0.8rem;
  }
  .information-page-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-items: start;
    gap: clamp(18px, 2.5vw, 28px);
  }
  .information-page-content {
    min-width: 0;
  }
  .information-page-sidebar {
    min-width: 0;
  }
  .information-page :global(.information-page-navigation) {
    padding: 10px;
  }
  .information-page-sidebar h2,
  .information-page-sidebar h3 {
    margin: 4px 8px 10px;
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }
  .information-page-sidebar nav {
    display: grid;
    gap: 14px;
  }
  .information-page-sidebar h3 {
    margin-top: 0;
  }
  .information-page-navigation-group {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 6px;
  }
  .information-page-sidebar :global(.information-page-navigation-link) {
    min-width: 0;
    min-height: 42px;
    padding: 8px 10px;
    gap: var(--role-space-2, 8px);
    justify-content: flex-start;
    text-align: left;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .information-page-sidebar :global(.information-page-navigation-link svg) {
    flex: 0 0 auto;
  }
  .information-page-message {
    display: grid;
    justify-items: start;
    gap: 10px;
  }
  .information-page-message--error {
    color: var(--text);
  }
  .information-page-message p {
    margin: 0;
    color: var(--muted);
  }
  .information-page-skeleton {
    width: 100%;
    height: 14px;
    border-radius: 8px;
    background: color-mix(in srgb, var(--text) 9%, transparent);
  }
  .information-page-skeleton--short {
    width: 56%;
  }
  .information-page :global(.information-page-card) {
    overflow: hidden;
    padding: clamp(18px, 4vw, 36px);
  }
  @media (min-width: 640px) {
    .information-page {
      padding-right: max(28px, var(--safe-inline));
      padding-left: max(28px, var(--safe-inline));
    }
    .information-page-navigation-group {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  @media (min-width: 900px) {
    .information-page-layout--with-sidebar {
      grid-template-columns: 300px minmax(0, 1fr);
    }
    .information-page-sidebar {
      position: sticky;
      top: max(18px, var(--content-safe-area-top));
    }
    .information-page-navigation-group {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
