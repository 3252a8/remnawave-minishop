<script module lang="ts">
  import type { Component } from "svelte";
  import type { VoidAction } from "$lib/webapp/types.js";

  export type FootLink = {
    id: string;
    label: string;
    icon: Component<{ size?: number | string }>;
    onclick: VoidAction;
  };
  export type FootDocument = { id: string; title: string; href?: string; onclick?: VoidAction };
</script>

<script lang="ts">
  import Card from "$components/ui/card.svelte";
  import Spinner from "$components/ui/spinner.svelte";
  import { LogOut } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";

  // «The foot»: where to turn for help as buttons, the documents small under them, the way
  // out quiet in its corner.
  let {
    links,
    documents,
    onlogout,
    t,
  }: {
    links: readonly FootLink[];
    /** Null while they are being loaded. */
    documents: readonly FootDocument[] | null;
    /** Null inside Telegram: there is no session to leave. */
    onlogout: VoidAction | null;
    t: Translate;
  } = $props();
</script>

{#if links.length || documents === null || documents.length || onlogout}
  <Card data-part="settings.group" class="settings-foot">
    <div class="settings-foot-sheet">
      {#if links.length}
        <div class="settings-foot-links">
          {#each links as { id, label, icon: Icon, onclick } (id)}
            <button type="button" data-part="list.row" data-webapp-action={id} {onclick}>
              <Icon size={21} /><span>{label}</span>
            </button>
          {/each}
        </div>
      {/if}
      {#if documents === null || documents.length || onlogout}
        <div class="settings-foot-end">
          <div class="settings-foot-documents">
            {#if documents === null}
              <span role="status" aria-busy="true"><Spinner />{t("wa_loading")}</span>
            {:else}
              {#each documents as document (document.id)}
                {#if document.href}<a href={document.href}>{document.title}</a>
                {:else}<button type="button" onclick={document.onclick}>{document.title}</button
                  >{/if}
              {/each}
            {/if}
          </div>
          {#if onlogout}
            <button
              class="settings-foot-out"
              type="button"
              data-webapp-action="logout"
              onclick={onlogout}
            >
              <LogOut size={17} />{t("wa_logout")}
            </button>
          {/if}
        </div>
      {/if}
    </div>
  </Card>
{/if}
