<script lang="ts">
  import Input from "$components/ui/input.svelte";
  import Button from "$components/ui/button.svelte";
  import AdminButton from "./admin/AdminButton.svelte";
  import { Check, Copy, QrCode } from "$components/ui/icons.js";
  import { cn } from "$lib/utils.js";

  let {
    value = "",
    copyLabel,
    inputLabel,
    unavailableLabel = "",
    variant = "webapp",
    copied = false,
    stackOnPhone = false,
    oncopy = () => {},
    qrLabel = "",
    onqr = () => {},
    class: className = "",
  }: {
    value?: string;
    copyLabel: string;
    inputLabel: string;
    unavailableLabel?: string;
    variant?: "admin" | "webapp";
    copied?: boolean;
    stackOnPhone?: boolean;
    oncopy?: (value: string) => void;
    /** Adds a QR code button with this accessible label (webapp variant). */
    qrLabel?: string;
    onqr?: (value: string) => void;
    class?: string;
  } = $props();
</script>

{#snippet content()}
  {copyLabel}{#if copied}<Check size={17} />{:else}<Copy size={17} />{/if}
{/snippet}

<div
  class={cn("copy-link-field", className)}
  data-variant={variant}
  data-stack={stackOnPhone || undefined}
  data-qr={qrLabel && variant === "webapp" ? "true" : undefined}
>
  <Input
    readonly
    value={value || unavailableLabel}
    aria-label={inputLabel}
    onclick={(event) => event.currentTarget.select()}
  />
  {#if variant === "admin"}
    <AdminButton disabled={!value} onclick={() => oncopy(value)}>
      {@render content()}
    </AdminButton>
  {:else}
    <Button variant="secondary" disabled={!value} onclick={() => oncopy(value)}
      >{@render content()}</Button
    >
    {#if qrLabel}
      <Button
        variant="secondary"
        size="icon"
        aria-label={qrLabel}
        title={qrLabel}
        disabled={!value}
        onclick={() => onqr(value)}
      >
        <QrCode size={17} />
      </Button>
    {/if}
  {/if}
</div>

<style>
  .copy-link-field {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: stretch;
    gap: 8px;
    min-width: 0;
    --copy-field-height: 44px;
  }
  .copy-link-field[data-qr="true"] {
    grid-template-columns: minmax(0, 1fr) auto auto;
  }
  .copy-link-field[data-variant="admin"] {
    --copy-field-height: 36px;
  }
  .copy-link-field :global(.input),
  .copy-link-field :global(.btn),
  .copy-link-field :global(.admin-btn) {
    height: var(--copy-field-height);
    min-height: var(--copy-field-height);
  }
  .copy-link-field :global(.input) {
    min-width: 0;
    width: 100%;
    font-size: 12px;
  }
  .copy-link-field :global(svg) {
    flex-shrink: 0;
  }
  /* On a phone the link gets its own row; squeezed next to two buttons it showed
     only ~100px ("https://t.me/") of what the user is about to share. */
  @media (max-width: 480px) {
    .copy-link-field[data-stack],
    .copy-link-field[data-variant="webapp"] {
      grid-template-columns: minmax(0, 1fr);
    }
    .copy-link-field[data-variant="webapp"][data-qr="true"] {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .copy-link-field[data-variant="webapp"] :global(.input) {
      grid-column: 1 / -1;
    }
  }
</style>
