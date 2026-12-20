<script lang="ts">
  import { isUnsafeAppUrl } from "$lib/webapp/appLinks";
  import {
    MARK_TAGS,
    orderedMarks,
    telegramHtmlToDoc,
    type InlineNode,
    type Mark,
  } from "./telegramHtml";

  let { wire, samples = {} }: { wire: string; samples?: Record<string, string> } = $props();
  const doc = $derived(telegramHtmlToDoc(wire));
</script>

{#snippet marked(text: string, marks: Mark[], depth: number)}
  {#if depth === 0}{text}{:else}
    {const mark = $derived(marks[depth - 1])}
    {#if mark.type === "link"}
      {const href = $derived(mark.attrs?.href?.trim())}
      {#if href && !isUnsafeAppUrl(href)}<a {href}>{@render marked(text, marks, depth - 1)}</a
        >{:else}{@render marked(text, marks, depth - 1)}{/if}
    {:else}<svelte:element this={MARK_TAGS[mark.type]}
        >{@render marked(text, marks, depth - 1)}</svelte:element
      >{/if}
  {/if}
{/snippet}

{#snippet inline(nodes: InlineNode[])}
  {#each nodes as node (node)}
    {#if node.type === "hardBreak"}<br />{:else if node.type === "shortcode"}<span
        class="broadcast-preview-chip"
        >{samples[node.attrs.name] ?? "{" + node.attrs.name + "}"}</span
      >{:else}
      {const marks = $derived(orderedMarks(node.marks))}
      {@render marked(
        node.type === "customEmoji" ? node.attrs.fallback : node.text,
        marks,
        marks.length
      )}
    {/if}
  {/each}
{/snippet}

{#each doc.content as block (block)}
  {#if block.type === "codeBlock"}<pre>{block.content?.map((node) => node.text).join("") ?? ""}</pre
    >
  {:else if block.type === "blockquote"}<blockquote
      >{#each block.content as line, i (line)}{#if i}<br />{/if}{@render inline(
          line.content ?? []
        )}{/each}</blockquote
    >
  {:else}<p
      >{#if block.content?.length}{@render inline(block.content)}{:else}<br />{/if}</p
    >{/if}
{/each}
