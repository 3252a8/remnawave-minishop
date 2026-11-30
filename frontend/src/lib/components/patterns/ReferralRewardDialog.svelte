<script lang="ts">
  import Dialog from "$components/ui/dialog.svelte";
  import Button from "$components/ui/button.svelte";
  import { WalletCards, CalendarDays, CheckCircle2 } from "$components/ui/icons.js";
  import { StatusMessage } from "$components/patterns/webapp/index.js";

  type Choice = "days" | "balance";
  let {
    current,
    labels,
    onconfirm,
    onclose,
  }: {
    current: Choice;
    labels: {
      title: string;
      description: string;
      days: string;
      balance: string;
      confirm: string;
      cancel: string;
      error: string;
    };
    onconfirm: (value: Choice) => Promise<boolean>;
    onclose: () => void;
  } = $props();
  let draft = $state<Choice | null>(null);
  let busy = $state(false);
  let failed = $state(false);
  const options = ["days", "balance"] as const;

  async function confirm() {
    if (!draft || draft === current || busy) return;
    busy = true;
    failed = false;
    try {
      if (await onconfirm(draft)) onclose();
      else failed = true;
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
</script>

<Dialog
  open
  portal
  title={labels.title}
  description={labels.description}
  closeLabel={labels.cancel}
  onclose={() => {
    if (!busy) onclose();
  }}
  class="referral-reward-dialog"
>
  <div class="reward-options">
    {#each options as choice (choice)}
      <Button
        variant="outline"
        class="reward-option"
        disabled={busy}
        aria-pressed={(draft ?? current) === choice}
        onclick={() => {
          draft = choice;
          failed = false;
        }}
      >
        {#if choice === "days"}<CalendarDays size={20} />{:else}<WalletCards size={20} />{/if}
        <span>{labels[choice]}</span>
        {#if (draft ?? current) === choice}<CheckCircle2 size={18} />{/if}
      </Button>
    {/each}
  </div>
  {#if failed}<StatusMessage error>{labels.error}</StatusMessage>{/if}
  {#snippet footer()}
    <Button variant="ghost" disabled={busy} onclick={onclose}>{labels.cancel}</Button>
    <Button disabled={busy || !draft || draft === current} onclick={confirm}
      >{labels.confirm}</Button
    >
  {/snippet}
</Dialog>

<style>
  .reward-options {
    display: grid;
    gap: 8px;
  }
  .reward-options :global(.reward-option) {
    display: flex;
    width: 100%;
    justify-content: flex-start;
    padding: 12px;
    gap: 12px;
  }
  .reward-options :global(.reward-option[aria-pressed="true"]) {
    border-color: var(--accent);
  }
  .reward-options span {
    flex: 1;
    text-align: start;
  }
</style>
