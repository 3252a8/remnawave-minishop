<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Input from "$components/ui/input.svelte";
  import { Check, Ticket, X } from "$components/ui/icons.js";
  import type { StringAction, Translate, VoidAction } from "$lib/webapp/types.js";
  import { cutTicket } from "../home/ticketShape.js";
  import PreviewExample from "../PreviewExample.svelte";

  // The promo code as a view of a theme, in «Bonuses» and in «Settings»: «A line» — the field
  // and its button — or «A ticket», its stub the button. The answer takes the place of the
  // field; an error stands in words under it. An accepted ticket is torn: its stub lies apart.
  let {
    view,
    id,
    example = false,
    code,
    busy,
    error,
    status,
    failed,
    apply,
    change,
    t,
  }: {
    view: "line" | "ticket";
    id?: string;
    example?: boolean;
    code: string;
    busy: boolean;
    /** The refusal of the code, or a word that there is none to send. */
    error: string;
    status: string;
    failed: boolean;
    apply: VoidAction;
    change: StringAction;
    t: Translate;
  } = $props();

  const filled = $derived(Boolean(code.trim()));
  /** The server took the code and the field is empty again. */
  const done = $derived(Boolean(status) && !failed && !filled);
  /** The code waits for a purchase: what it will do there. */
  const effect = $derived(status && !failed && filled ? status : "");
  const refusal = $derived(error || (failed ? status : ""));
  const errorId = $props.id();
</script>

{#snippet field()}
  <Input
    class="code-field"
    value={code}
    maxlength={100}
    readonly={Boolean(effect)}
    placeholder={t(view === "line" ? "wa_promo_tariff_code_label" : "wa_promo_enter")}
    aria-label={t("wa_activate_promo_title")}
    aria-invalid={refusal ? "true" : undefined}
    aria-describedby={refusal ? errorId : undefined}
    autocomplete="off"
    oninput={(event: Event) => change((event.currentTarget as HTMLInputElement).value)}
    onkeydown={(event: KeyboardEvent) => {
      if (event.key === "Enter" && !busy && !effect) apply();
    }}
  />
{/snippet}
{#snippet clear()}
  {#if filled}
    <Button
      variant="icon"
      size="icon"
      class="code-clear"
      aria-label={t("wa_remove")}
      onclick={() => change("")}
    >
      <X size={15} />
    </Button>
  {/if}
{/snippet}
{#snippet answer()}
  {#if refusal}<p id={errorId} class="code-note is-bad" role="alert">{refusal}</p>
  {:else if effect}<p class="code-note is-good" role="status">{effect}</p>{/if}
{/snippet}

{#if view === "ticket" && done}
  <div class="code-torn" {id}>
    <Card class="code-torn-body">
      <p role="status">{status}</p>
      <button class="bonus-link" type="button" onclick={() => change("")}
        >{t("wa_promo_another")}</button
      >
    </Card>
    <Card class="code-torn-stub"><Check size={22} /><span>{t("wa_promo_accepted")}</span></Card>
  </div>
{:else if view === "ticket"}
  <Card class="code-ticket" {id}>
    <div
      class={["code-ticket-sheet", { "is-filled": filled }]}
      {@attach (content) => cutTicket(content, ".code-ticket", ".code-ticket-stub")}
    >
      <div class="code-ticket-body">
        <span class="bonus-note"
          >{t("wa_promo_tariff_code_label")}{#if example}<PreviewExample {t} />{/if}</span
        >
        <div class="code-ticket-field">{@render field()}{@render clear()}</div>
        {@render answer()}
      </div>
      <div class="code-ticket-stub">
        {#if effect}
          <span class="code-ticket-done"><Check size={22} />{t("wa_promo_applied")}</span>
        {:else}
          <Button variant={filled ? "default" : "ghost"} onclick={apply} disabled={busy}>
            <Ticket size={22} /><span>{t("wa_activate")}</span>
          </Button>
        {/if}
      </div>
    </div>
  </Card>
{:else}
  <Card class="code-line{refusal ? ' is-refused' : ''}" {id}>
    <div class="bonus-sheet" data-view="code">
      <div class="code-line-row">
        {#if done}
          <span class="code-line-icon is-good"><Check size={18} /></span>
          <p class="code-line-done" role="status">{status}</p>
          <Button variant="secondary" onclick={() => change("")}
            >{t("wa_promo_another_short")}</Button
          >
        {:else}
          <span class="code-line-icon"><Ticket size={18} /></span>
          {@render field()}
          {#if example}<PreviewExample {t} />{/if}
          {@render clear()}
          {#if effect}
            <span class="code-line-icon is-good"><Check size={18} /></span>
          {:else}
            <Button variant={filled ? "default" : "secondary"} onclick={apply} disabled={busy}
              >{t("wa_activate")}</Button
            >
          {/if}
        {/if}
      </div>
      {@render answer()}
    </div>
  </Card>
{/if}
