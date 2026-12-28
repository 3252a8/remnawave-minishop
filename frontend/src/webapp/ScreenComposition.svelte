<script lang="ts" generics="T extends string">
  import { getContext, untrack, type Snippet } from "svelte";
  import { innerWidth } from "svelte/reactivity/window";
  import { isPluginBlock } from "$lib/theme/pluginBlocks";
  import { outlineStyle } from "$lib/theme/blockOutline";
  import UserExtensionPoint from "./extensions/UserExtensionPoint.svelte";
  import { USER_COMPOSITION, type UserCompositionContext } from "./extensions/compositionContext";
  import { filledRows, type ComposedCell } from "$lib/theme/composition";
  import { phoneCells } from "$lib/theme/phoneWidths";
  import { joinedBlocks } from "$lib/webapp/joinedBlocks";
  import { previewFocus, previewing } from "$lib/webapp/builderPreview.svelte";
  import { sampledBlocks } from "$lib/webapp/previewSamples";

  // The blocks of a screen of the cabinet (lib/theme/composition.ts). With a theme's
  // arrangement every block stands in its cell of the grid of six columns
  // (styles/theme-composition.css): as wide as the theme says, with its variant; the
  // blocks of a row that is filled (`data-fill`) share the place of an empty one; a phone
  // has widths and rows of its own (`data-phone-width`, `data-phone-fill`). Without
  // one the blocks are drawn as the core draws them, with no wrapper of their own — or
  // inside the screen's own (`always`, the home screen's `.home-bottom`). In the theme
  // editor's preview the block being set up is in sight, by an example when it has nothing
  // to show (webapp/preview).
  let {
    cells,
    composed,
    block,
    sample,
    always = false,
    joined = false,
    class: className = "screen-grid",
    cellClass = "screen-cell",
    ...attributes
  }: {
    cells: readonly ComposedCell<T>[];
    /** The theme arranges the screen: every block in a cell of the grid. */
    composed: boolean;
    block: Snippet<[ComposedCell<T>]>;
    /** The screen's own example of a block, one element, for the theme editor's preview. */
    sample?: Snippet<[ComposedCell<T>]>;
    /** The screen keeps a wrapper of its own even without a theme's arrangement. */
    always?: boolean;
    /** The theme leaves no gap: the blocks read as one surface. */
    joined?: boolean;
    class?: string;
    cellClass?: string;
    [attribute: `data-${string}`]: string | undefined;
  } = $props();
  const filled = $derived(filledRows(cells));
  const onPhone = $derived(phoneCells(cells, filled));
  // The pictures of the blocks: their code comes with the first theme that has one.
  let view = $state.raw<typeof import("./blockPictureView") | null>(null);
  const pictured = $derived(composed && cells.some((cell) => cell.picture));
  $effect(() => {
    if (pictured && !view)
      void import("./blockPictureView").then(
        (module) => (view = module),
        () => {}
      );
  });
  const extensions = getContext<UserCompositionContext | undefined>(USER_COMPOSITION);
  const sampled = $derived(
    sampledBlocks(cells, previewFocus.block, (innerWidth.current ?? 0) >= 1024)
  );
  let report = $state.raw<typeof import("./preview/blocksReport") | null>(null);
  $effect(() => {
    if (previewing.on && !report)
      void import("./preview/blocksReport").then(
        (module) => (report = module),
        () => {}
      );
  });
  /** Of the sampled blocks, those that draw nothing now: an example stands for them. */
  let empty = $state.raw<ReadonlySet<string>>(new Set());
  const watched = (type: string) => (mark: HTMLElement) =>
    report?.watchEmpty(mark, (is) => {
      const before = untrack(() => empty);
      if (before.has(type) === is) return;
      empty = new Set(is ? [...before, type] : [...before].filter((other) => other !== type));
    });
  $effect(() => {
    const type = previewFocus.block;
    // Every change of the blocks too: a wider one may leave the screen.
    if (cells.length && type) void report?.showBlock(type);
  });
</script>

{#snippet example(cell: ComposedCell<T>)}
  {#if sample && !isPluginBlock(cell.type)}{@render sample(cell)}
  {:else}
    {#await import("./preview/BlockSample.svelte") then { default: Sample }}
      <Sample name={previewFocus.names[cell.type] ?? ""} t={extensions?.t ?? ((key) => key)} />
    {/await}
  {/if}
{/snippet}
{#snippet draw(cell: ComposedCell<T>)}
  {#if sampled.has(cell.type)}
    <span hidden data-preview-block={cell.type} {@attach watched(cell.type)}></span>
  {/if}
  <!-- A block of a plugin is the engine's: no screen knows of it. -->
  {#if !isPluginBlock(cell.type)}{@render block(cell)}
  {:else if extensions?.arranged.has(cell.type)}<UserExtensionPoint target={cell.type} />{/if}
  {#if sampled.has(cell.type)}
    <span hidden data-preview-end></span>
    {#if empty.has(cell.type)}{@render example(cell)}{/if}
  {/if}
{/snippet}

{#if composed || always}
  <div
    class={className}
    data-composed={composed ? "" : undefined}
    {...attributes}
    {@attach joined && joinedBlocks}
    {@attach composed && report?.watchBlocks}
  >
    {#each cells as cell (cell.type)}
      {#if composed}
        <div
          class={cellClass}
          data-block={cell.type}
          data-width={cell.width}
          data-variant={cell.variant || undefined}
          data-fill={filled.has(cell.type) ? "" : undefined}
          data-phone-width={onPhone.get(cell.type)?.width}
          data-phone-fill={onPhone.get(cell.type)?.fill ? "" : undefined}
          data-kept={cell.kept ? "" : undefined}
          data-outline={cell.outline ? "" : undefined}
          data-outline-tint={cell.outline && cell.outline.tint !== false ? "" : undefined}
          style={cell.outline ? outlineStyle(cell.outline) : undefined}
          {@attach view && cell.picture ? view.blockPicture(cell.picture) : undefined}
        >
          {@render draw(cell)}
        </div>
      {:else}
        {@render draw(cell)}
      {/if}
    {/each}
  </div>
{:else}
  {#each cells as cell (cell.type)}
    {@render draw(cell)}
  {/each}
{/if}
