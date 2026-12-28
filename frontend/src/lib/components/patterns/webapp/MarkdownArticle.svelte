<script lang="ts">
  import { renderMarkdown } from "$lib/webapp/markdown.js";

  // The one place where the text of a public document becomes HTML: raw markup stays
  // text and links are constrained by renderMarkdown.
  let {
    markdown,
    guide = false,
  }: {
    markdown: string;
    /** A short instruction inside a screen: smaller text and numbered steps as badges. */
    guide?: boolean;
  } = $props();

  const html = $derived(renderMarkdown(markdown));
</script>

<article class={["information-markdown", { "is-guide": guide }]}>{@html html}</article>

<style>
  .information-markdown {
    max-width: 76ch;
    margin: 0 auto;
    overflow-wrap: anywhere;
    color: var(--text);
    font-size: clamp(0.975rem, 1.1vw, 1.05rem);
    line-height: 1.72;
  }
  .information-markdown :global(:first-child) {
    margin-top: 0;
  }
  .information-markdown :global(:last-child) {
    margin-bottom: 0;
  }
  .information-markdown :global(h1),
  .information-markdown :global(h2),
  .information-markdown :global(h3),
  .information-markdown :global(h4) {
    margin: 1.7em 0 0.65em;
    color: var(--text);
    line-height: 1.22;
    font-weight: 700;
  }
  .information-markdown :global(h1) {
    font-size: clamp(1.7rem, 3vw, 2.15rem);
  }
  .information-markdown :global(h2) {
    font-size: clamp(1.35rem, 2.3vw, 1.65rem);
  }
  .information-markdown :global(h3) {
    font-size: clamp(1.12rem, 1.8vw, 1.3rem);
  }
  .information-markdown :global(h4) {
    font-size: 1rem;
  }
  .information-markdown :global(p),
  .information-markdown :global(ul),
  .information-markdown :global(ol),
  .information-markdown :global(blockquote) {
    margin: 0 0 1.15em;
  }
  .information-markdown :global(ul),
  .information-markdown :global(ol) {
    padding-left: 1.5em;
  }
  .information-markdown :global(li + li) {
    margin-top: 0.38em;
  }
  .information-markdown :global(a) {
    color: var(--accent-readable, var(--accent));
    text-underline-offset: 2px;
  }
  .information-markdown :global(blockquote) {
    padding: 0.1em 0 0.1em 16px;
    border-left: 3px solid var(--accent);
    color: var(--muted);
  }
  .information-markdown :global(code) {
    padding: 0.15em 0.35em;
    border-radius: 5px;
    background: var(--role-surface-sunken, var(--panel-2));
    font-size: 0.9em;
  }
  .information-markdown :global(pre) {
    overflow-x: auto;
    margin: 0 0 1.15em;
    padding: var(--role-space-4, 16px);
    border-radius: var(--radius-inner);
    background: var(--role-surface-sunken, var(--panel-2));
  }
  .information-markdown :global(pre code) {
    padding: 0;
    background: transparent;
  }
  .information-markdown :global(img) {
    display: block;
    max-width: 100%;
    height: auto;
    margin: 1em auto;
    border-radius: var(--radius-inner);
  }
  .information-markdown :global(table) {
    display: block;
    margin: 0 0 1.15em;
    width: max-content;
    max-width: 100%;
    overflow-x: auto;
    border-collapse: collapse;
  }
  .information-markdown :global(th),
  .information-markdown :global(td) {
    padding: 10px 12px;
    border: 1px solid var(--border);
    text-align: left;
  }
  .information-markdown :global(hr) {
    height: 1px;
    margin: 1.8em 0;
    border: 0;
    background: var(--border);
  }
  .information-markdown.is-guide {
    max-width: none;
    margin: 0;
    font-size: 15px;
    line-height: 1.5;
  }
  .is-guide :global(h1),
  .is-guide :global(h2) {
    font-size: 17px;
  }
  .is-guide :global(h3),
  .is-guide :global(h4) {
    font-size: 15px;
  }
  .is-guide :global(:is(p, ul, ol, blockquote, pre, table)) {
    margin-bottom: 14px;
  }
  .is-guide > :global(:last-child) {
    margin-bottom: 0;
  }
  .is-guide > :global(ol) {
    display: grid;
    gap: 12px;
    padding: 0;
    list-style: none;
  }
  .is-guide > :global(ol > li) {
    position: relative;
    min-height: 24px;
    margin: 0;
    padding-left: 36px;
  }
  .is-guide > :global(ol > li::before) {
    content: counter(list-item);
    position: absolute;
    top: -1px;
    left: 0;
    display: grid;
    width: 24px;
    height: 24px;
    place-items: center;
    border-radius: var(--radius-inner);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    color: var(--accent-readable, var(--accent));
    font-size: 13px;
    font-weight: 700;
    line-height: 1;
  }
  .is-guide > :global(ol + p:last-child) {
    color: var(--muted);
    font-size: 14px;
  }
</style>
