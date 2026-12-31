<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import { Sliders } from "$components/ui/icons.js";
  import { Switch } from "$components/ui/primitives.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import {
    buttonAudience,
    buttonStep,
    providerEnabled,
    type PaymentProvider,
  } from "$lib/admin/settingsPayments";
  import { settingsFieldAnchorKey } from "$lib/admin/settingsSections";
  import PaymentMark from "./PaymentMark.svelte";
  import { stepName } from "./paymentWords";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The payment systems as a library: the ones in use first, each saying whether it works,
  // the rest one press away.
  let {
    providers,
    broken,
    onopen,
  }: {
    providers: readonly PaymentProvider[];
    /** The server found the system on but not configured. */
    broken: (provider: PaymentProvider) => boolean;
    onopen: (id: string) => void;
  } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  let query = $state("");
  // A system switched off here stays in its place until the change is saved.
  const inUse = (provider: PaymentProvider) =>
    providerEnabled(provider, tools.value) || providerEnabled(provider, (field) => field.value);
  const used = $derived(providers.filter(inUse));
  const free = $derived(providers.filter((provider) => !inUse(provider)));
  const found = $derived(
    free.filter((provider) => provider.id.toLowerCase().includes(query.trim().toLowerCase()))
  );

  function line(provider: PaymentProvider): string {
    if (!providerEnabled(provider, tools.value)) return at("disabled", {}, "Disabled");
    if (broken(provider)) return at("settings_payment_broken");
    const met = provider.buttons.flatMap((button) => {
      const audience = buttonAudience(provider, button, tools.value);
      return audience === "none" ? [] : [{ audience, step: buttonStep(provider, button) }];
    });
    if (!met.length) return at("settings_payment_no_buttons");
    const names = met.map(({ step }) => stepName(at, step)).join(", ");
    return met.every(({ audience }) => audience === "admins")
      ? `${names} · ${at("settings_payment_admins")}`
      : names;
  }
</script>

<section aria-labelledby="payment-used">
  <h3 id="payment-used" class="payment-library-title">
    {at("settings_payment_used")} <small>{used.length}</small>
  </h3>
  {#if used.length}
    <ul class="payment-library">
      {#each used as provider (provider.id)}
        {const bad = $derived(providerEnabled(provider, tools.value) && broken(provider))}
        <li class={["payment-card", { "is-broken": bad }]} data-payment-provider={provider.id}>
          <PaymentMark {provider} size={40} />
          <div>
            <strong>{provider.id}</strong>
            <small>{line(provider)}</small>
          </div>
          {#if provider.toggle}
            {const toggle = $derived(provider.toggle)}
            <span data-settings-anchor={settingsFieldAnchorKey(toggle.key)}>
              <Switch.Root
                class="admin-switch-root"
                aria-label={provider.id}
                checked={Boolean(tools.value(toggle))}
                onCheckedChange={(checked) => tools.setBool(toggle, checked)}
                ><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
              >
            </span>
          {/if}
          <AdminButton
            data-open-provider={provider.id}
            aria-label={`${at("settings_payment_open")}: ${provider.id}`}
            onclick={() => onopen(provider.id)}
            ><Sliders size={15} />{at("settings_payment_open")}</AdminButton
          >
        </li>
      {/each}
    </ul>
  {:else}
    <p class="settings-card-note">{at("health_no_payment_methods")}</p>
  {/if}
</section>

{#if free.length}
  <section aria-labelledby="payment-free">
    <div class="payment-library-head">
      <h3 id="payment-free" class="payment-library-title">
        {at("settings_payment_free")} <small>{free.length}</small>
      </h3>
      <Input
        class="input"
        type="search"
        aria-label={at("settings_payment_find")}
        placeholder={at("settings_payment_find")}
        bind:value={query}
      />
    </div>
    <ul class="payment-library is-free">
      {#each found as provider (provider.id)}
        <li>
          <button
            type="button"
            class="payment-free"
            data-open-provider={provider.id}
            onclick={() => onopen(provider.id)}
            ><PaymentMark {provider} size={30} /><span>{provider.id}</span></button
          >
        </li>
      {:else}
        <li class="settings-card-note">{at("settings_search_no_results")}</li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  .payment-library-title {
    margin: 0 0 12px;
    font-size: 15px;
    font-weight: 700;
  }
  .payment-library-title small {
    margin-left: 6px;
    color: var(--admin-muted);
    font-size: 13px;
    font-weight: 400;
  }
  .payment-library-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 16px;
    margin-bottom: 12px;
  }
  .payment-library-head h3 {
    margin: 0;
  }
  .payment-library-head > :global(.input) {
    flex: 0 1 220px;
    width: auto;
  }
  @container settings-main (max-width: 520px) {
    .payment-library-head > :global(.input) {
      flex-basis: 100%;
    }
  }
  .payment-library {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr));
    gap: 12px;
    margin: 0 0 24px;
    padding: 0;
    list-style: none;
  }
  .payment-library.is-free {
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 160px), 1fr));
    gap: 10px;
  }
  .payment-card {
    display: grid;
    grid-template-columns: 40px minmax(0, 1fr) auto;
    grid-template-rows: 1fr auto;
    align-items: center;
    gap: 12px;
    min-width: 0;
    padding: 14px 16px;
    border: 1px solid var(--admin-border);
    border-radius: 16px;
    background: var(--admin-surface);
  }
  .payment-card.is-broken {
    border-color: color-mix(in srgb, var(--danger) 55%, var(--admin-border));
  }
  .payment-card > div {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  .payment-card strong {
    font-size: 15px;
  }
  .payment-card small {
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.4;
  }
  .payment-card.is-broken small {
    color: var(--danger-text, var(--danger));
  }
  .payment-card > :global(.admin-btn) {
    grid-column: 1 / -1;
  }
  .payment-free {
    display: flex;
    align-items: center;
    gap: 11px;
    width: 100%;
    min-height: 54px;
    padding: 8px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 13px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  .payment-free span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .payment-free:hover {
    background: var(--admin-surface);
  }
  .payment-free:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
</style>
