<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Dialog } from "$components/ui/index.js";
  import { ArrowLeft, Eye } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types";
  import BuilderConfirm from "./BuilderConfirm.svelte";

  // The frame of an appearance editor: the header (back, name, state and the editor's
  // own actions), the steps, the settings and the preview beside them. Below a tablet
  // the preview opens over the settings. Leaving with unsaved changes asks first, and
  // so does closing the page.
  let {
    at,
    open,
    ready,
    title,
    status,
    dirty,
    busy = false,
    backLabel,
    previewLabel,
    leave,
    beside,
    previewMode,
    previewOpen = $bindable(false),
    head = $bindable(null),
    aside = $bindable(null),
    attributes = {},
    focusOnOpen = true,
    actions,
    rail,
    main,
    preview,
    onasked,
    onleave,
  }: {
    at: Translate;
    open: boolean;
    /** What the editor draws is known: until then the dialog stays empty. */
    ready: boolean;
    title: string;
    /** "Not saved", or what was just done. */
    status: string;
    dirty: boolean;
    /** A request runs: the editor is left once it has ended. */
    busy?: boolean;
    backLabel: string;
    previewLabel: string;
    /** The question before unsaved changes are dropped. */
    leave: { title: string; text: string; stay: string; discard: string };
    /** The preview stands beside the settings (tablets and wider). */
    beside: boolean;
    /** A computer in the preview: it takes more room, or the whole editor. */
    previewMode?: "wide" | "large";
    previewOpen?: boolean;
    head?: HTMLElement | null;
    aside?: HTMLElement | null;
    /** Data attributes of the editor: what is edited, for themes and tests. */
    attributes?: Record<string, string | boolean | undefined>;
    /** Off when the editor opens at a setting: that one takes the focus. */
    focusOnOpen?: boolean;
    actions: Snippet;
    rail: Snippet;
    main: Snippet;
    preview: Snippet;
    /** The question before leaving is shown. */
    onasked?: () => void;
    /** The editor is left: what it changed is dropped. */
    onleave: () => void;
  } = $props();

  let confirmLeave = $state(false);
  /** Back was pressed while a request ran: it is answered at once and done after it. */
  let leaving = $state(false);
  const stateLabel = $derived(leaving ? at("builder_leaving") : status);

  $effect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  });

  $effect(() => {
    if (busy || !leaving) return;
    leaving = false;
    // What could not be saved keeps the editor open, with the reason in it.
    if (!untrack(() => dirty)) doLeave();
  });

  function requestClose() {
    if (busy) leaving = true;
    else if (dirty) {
      confirmLeave = true;
      onasked?.();
    } else doLeave();
  }
  function doLeave() {
    confirmLeave = false;
    onleave();
  }
</script>

<Dialog
  {open}
  {title}
  class="admin-dialog cb-editor-dialog"
  portal
  mobileFullscreen
  {focusOnOpen}
  closeLabel={at("close")}
  showCloseButton={false}
  onclose={requestClose}
>
  {#snippet headerContent()}
    <div class="cb-editor-head" bind:this={head}>
      <AdminButton
        size="icon"
        class="cb-head-button"
        data-editor-back
        title={backLabel}
        aria-label={backLabel}
        onclick={requestClose}><ArrowLeft size={18} /></AdminButton
      >
      <div class="cb-editor-title">
        <h2 {title}>{title}</h2>
        <span class="cb-editor-state" role="status" title={stateLabel}>{stateLabel}</span>
      </div>
      <div class="cb-editor-actions">
        {#if !beside}
          <AdminButton class="cb-head-button" data-open-preview onclick={() => (previewOpen = true)}
            ><Eye size={16} />{previewLabel}</AdminButton
          >
        {/if}
        {@render actions()}
      </div>
    </div>
  {/snippet}
  {#if ready}
    <div class="cb-editor" {...attributes} data-preview={previewMode}>
      {@render rail()}
      <div class="cb-editor-main">
        {@render main()}
      </div>
      {#if beside}
        <aside class="cb-editor-aside" aria-label={previewLabel} bind:this={aside}>
          {@render preview()}
        </aside>
      {/if}
    </div>
  {/if}
</Dialog>

<Dialog
  open={previewOpen && !beside && ready}
  portal
  mobileFullscreen
  title={previewLabel}
  class="admin-dialog cb-preview-over"
  closeLabel={at("close")}
  onclose={() => (previewOpen = false)}
>
  {@render preview()}
</Dialog>

<BuilderConfirm
  {at}
  open={confirmLeave}
  title={leave.title}
  text={leave.text}
  back={leave.stay}
  action={leave.discard}
  danger
  onclose={() => (confirmLeave = false)}
  onconfirm={doLeave}
/>
