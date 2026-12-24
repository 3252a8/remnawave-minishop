<script lang="ts">
  import { onMount } from "svelte";
  import { FileText, LifeBuoy } from "$components/ui/icons.js";
  import type { DocumentKind } from "$lib/admin/documentForm.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    at,
    initial,
    onchoose,
  }: {
    at: Translate;
    /** The kind of the open tab: Enter is enough to go on with it. */
    initial: DocumentKind;
    onchoose: (kind: DocumentKind) => void;
  } = $props();

  let root = $state<HTMLElement | null>(null);
  const kinds = $derived([
    {
      kind: "article" as const,
      icon: LifeBuoy,
      name: at("create_article"),
      hint: at("create_article_hint"),
    },
    {
      kind: "document" as const,
      icon: FileText,
      name: at("create_document"),
      hint: at("create_document_hint"),
    },
  ]);
  const cards = () => Array.from(root?.querySelectorAll<HTMLElement>("button") ?? []);

  onMount(() => {
    root?.querySelector<HTMLElement>(`[data-create-kind="${initial}"]`)?.focus();
  });

  function moveFocus(event: KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const list = cards();
    const index = list.indexOf(document.activeElement as HTMLElement);
    list[(index + step + list.length) % list.length]?.focus();
  }
</script>

<div class="kind-choice" role="group" aria-label={at("create_title")} bind:this={root}>
  {#each kinds as { kind, icon: Icon, name, hint } (kind)}
    <button
      type="button"
      data-create-kind={kind}
      onclick={() => onchoose(kind)}
      onkeydown={moveFocus}
    >
      <span class="kind-choice-icon"><Icon size={24} aria-hidden="true" /></span>
      <strong>{name}</strong>
      <span class="kind-choice-hint">{hint}</span>
    </button>
  {/each}
</div>

<style>
  .kind-choice {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    padding: 2px;
  }
  button {
    display: grid;
    align-content: start;
    justify-items: start;
    gap: 8px;
    min-height: 168px;
    padding: 18px;
    border: 1px solid var(--admin-border-strong, var(--admin-border));
    border-radius: 12px;
    background: var(--admin-surface-2);
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition:
      border-color 0.14s ease,
      background-color 0.14s ease;
  }
  /* The focus is shown after a click too: it says what Enter will choose. */
  button:hover,
  button:focus {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 7%, var(--admin-surface-2));
  }
  button:focus {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 1px;
  }
  .kind-choice-icon {
    display: grid;
    width: 44px;
    height: 44px;
    margin-bottom: 4px;
    place-items: center;
    border-radius: 10px;
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    color: var(--accent-readable, var(--accent));
  }
  strong {
    font-size: 16px;
    line-height: 1.25;
  }
  .kind-choice-hint {
    color: var(--admin-muted);
    font-size: 13px;
    line-height: 1.45;
  }
  @media (max-width: 560px) {
    .kind-choice {
      grid-template-columns: minmax(0, 1fr);
    }
    button {
      grid-template-columns: auto minmax(0, 1fr);
      gap: 4px 14px;
      min-height: 0;
      padding: 16px;
    }
    .kind-choice-icon {
      grid-row: span 2;
      margin: 0;
    }
  }
</style>
