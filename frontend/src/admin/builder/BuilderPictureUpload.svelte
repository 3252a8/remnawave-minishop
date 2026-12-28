<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { FileInput } from "$components/ui/index.js";
  import { Upload } from "$components/ui/icons.js";
  import { PICTURE_ACCEPT } from "$lib/appearance/media/limits";

  // A picture from the computer for one place of a template or a theme: a button of a line,
  // or a whole tile among the pictures of a grid, which takes a dropped file too.
  let {
    pictures,
    label,
    uploadingLabel,
    failure,
    disabled = false,
    size = "default",
    accept = PICTURE_ACCEPT,
    refuse,
    place,
  }: {
    /** The shop's picture library (`createPictureLibrary`). */
    pictures: { upload(file: File): Promise<string> };
    label: string;
    uploadingLabel: string;
    /** Why a picture was not taken, in the editor's words. */
    failure: (cause: unknown, file: File) => string;
    disabled?: boolean;
    /** "sm" — one of the small buttons of a line, without the air over it. */
    /** "tile" — a cell of a grid of pictures, all of it the button; the error is a row over them. */
    size?: "default" | "sm" | "tile";
    /** The kinds of file the place takes; unset, every picture of the library. */
    accept?: string;
    /** Why the place does not take this file, "" when it does: a dialog of files offers any. */
    refuse?: (file: File) => string;
    /** Takes hold of the place the picture is for; the answer may come after it is gone. */
    place: () => (url: string) => void;
  } = $props();

  let input = $state<HTMLInputElement | null>(null);
  let busy = $state(false);
  let failed = $state("");
  let over = $state(false);
  const off = $derived(disabled || busy);

  function chosen(event: Event) {
    const field = event.currentTarget;
    if (!(field instanceof HTMLInputElement) || !field.files?.length) return;
    const file = field.files[0];
    field.value = "";
    void upload(file);
  }
  function dropped(event: DragEvent) {
    event.preventDefault();
    over = false;
    const file = event.dataTransfer?.files[0];
    if (file && !off) void upload(file);
  }
  async function upload(file: File) {
    if (busy) return;
    failed = refuse?.(file) || "";
    if (failed) return;
    busy = true;
    const put = place();
    try {
      put(await pictures.upload(file));
    } catch (cause) {
      failed = failure(cause, file);
    } finally {
      busy = false;
    }
  }
</script>

<div class={["cb-picture-upload", { "is-inline": size === "sm", "is-tile": size === "tile" }]}>
  <FileInput
    class="sr-only"
    {accept}
    tabindex={-1}
    aria-hidden="true"
    bind:element={input}
    onchange={chosen}
  />
  {#if size === "tile"}
    <button
      type="button"
      class={["cb-upload-tile", { "is-over": over && !off }]}
      disabled={off}
      aria-busy={busy}
      onclick={() => input?.click()}
      ondragover={(event) => {
        event.preventDefault();
        over = true;
      }}
      ondragleave={() => (over = false)}
      ondrop={dropped}><Upload size={20} /><span>{busy ? uploadingLabel : label}</span></button
    >
  {:else}
    <AdminButton {size} disabled={off} onclick={() => input?.click()}
      ><Upload size={14} />{busy ? uploadingLabel : label}</AdminButton
    >
  {/if}
  {#if failed}<p class="cb-note is-error" role="alert">{failed}</p>{/if}
</div>

<style>
  .cb-picture-upload {
    position: relative;
    display: grid;
    justify-items: start;
    gap: 8px;
    margin-top: 12px;
  }
  .cb-picture-upload.is-inline {
    margin-top: 0;
  }
  .cb-picture-upload.is-tile {
    display: contents;
  }
  .cb-picture-upload.is-tile > .is-error {
    grid-column: 1 / -1;
    order: -1;
    margin: 0;
    font-size: 13px;
  }
  .cb-upload-tile {
    display: grid;
    align-content: center;
    justify-items: center;
    align-self: start;
    gap: 6px;
    min-width: 0;
    aspect-ratio: 4 / 3;
    padding: 8px 6px;
    border: 1px dashed var(--admin-border-strong, var(--admin-border));
    border-radius: 11px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    font-size: 13px;
    font-weight: 500;
    line-height: 1.25;
    text-align: center;
    cursor: pointer;
  }
  .cb-upload-tile span {
    max-width: 100%;
    overflow-wrap: anywhere;
  }
  .cb-upload-tile:is(:hover, .is-over):not(:disabled) {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 8%, transparent);
  }
  .cb-upload-tile.is-over:not(:disabled) {
    border-style: solid;
  }
  .cb-upload-tile:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .cb-upload-tile:disabled {
    opacity: 0.55;
    cursor: default;
  }
</style>
