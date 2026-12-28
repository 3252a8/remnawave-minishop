<script lang="ts">
  import { ChevronDown, Fingerprint, Mail } from "$components/ui/icons.js";
  import { Switch } from "$components/ui/primitives.js";
  import ProviderLogo from "../../../webapp/auth/ProviderLogo.svelte";
  import type { AdminSettingField } from "$lib/admin/settingsSections";
  import { loginMethods, type LoginMethodId } from "$lib/admin/settingsLogin";
  import type { PlacedSetting } from "$lib/admin/settingsLayout";
  import LoginMethodHints from "./LoginMethodHints.svelte";
  import LoginProviderHelp from "./LoginProviderHelp.svelte";
  import SettingsCard from "./SettingsCard.svelte";
  import { getSettingsPage } from "./settingsPage.svelte";
  import { settingsFieldAnchorKey } from "$lib/admin/settingsSections";

  // The ways to sign in: each is one line with its switch, its settings open under it.
  let { placed }: { placed: readonly PlacedSetting[] } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const methods = $derived(loginMethods(placed));

  function state(toggle: AdminSettingField, fields: readonly AdminSettingField[]): string {
    if (!tools.value(toggle)) return at("disabled", {}, "Disabled");
    const advised = fields.some(
      (field) => field.key.endsWith("_LOGIN_RECOMMENDED") && tools.value(field)
    );
    return advised ? at("settings_login_advised") : at("enabled", {}, "Enabled");
  }
  const helped = (id: LoginMethodId) =>
    id === "google" || id === "yandex" || id === "discord" || id === "passkey" ? id : null;
</script>

<LoginMethodHints {at} configuredValue={tools.configured} onOpenSettingsPath={page.openPath} />
<section class="settings-card login-methods">
  {#each methods as method (method.id)}
    {const block = $derived(`method-${method.id}`)}
    {const open = $derived(page.isOpen(block))}
    {const name = $derived(at(`settings_subsection_${method.id}`, {}, method.id))}
    {const provider = $derived(helped(method.id))}
    <div class="login-method" data-login-method={method.id}>
      <div
        class="login-method-head"
        data-settings-anchor={settingsFieldAnchorKey(method.toggle.key)}
      >
        <button
          type="button"
          aria-expanded={open}
          aria-controls={open ? `settings-${block}` : undefined}
          data-settings-block={block}
          onclick={() => page.toggle(block)}
        >
          <span class="login-method-mark"
            >{#if method.id === "email"}<Mail
                size={20}
              />{:else if method.id === "passkey"}<Fingerprint size={20} />{:else}<ProviderLogo
                provider={method.id}
                size={20}
              />{/if}</span
          >
          <span class="login-method-name"
            ><strong>{name}</strong><small>{state(method.toggle, method.fields)}</small></span
          >
          <ChevronDown size={18} aria-hidden="true" />
        </button>
        <Switch.Root
          class="admin-switch-root"
          aria-label={tools.label(method.toggle)}
          checked={Boolean(tools.value(method.toggle))}
          onCheckedChange={(checked) => tools.setBool(method.toggle, checked)}
          ><Switch.Thumb class="admin-switch-thumb" /></Switch.Root
        >
      </div>
      {#if open}
        <div id={`settings-${block}`} class="login-method-body">
          {#if provider}<LoginProviderHelp {provider} />{/if}
          <SettingsCard id={`${block}-more`} fields={method.fields} rare={method.rare} />
        </div>
      {/if}
    </div>
  {/each}
</section>

<style>
  .login-method + .login-method {
    border-top: 1px solid var(--admin-border);
  }
  .login-method-head {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 8px 18px;
  }
  .login-method-head button {
    display: grid;
    grid-template-columns: 38px minmax(0, 1fr) 18px;
    flex: 1;
    align-items: center;
    gap: 14px;
    min-width: 0;
    min-height: 48px;
    padding: 0;
    border: 0;
    border-radius: 10px;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .login-method-head button:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 3px;
  }
  .login-method-head button > :global(svg) {
    color: var(--admin-muted);
    transition: transform 160ms ease;
  }
  .login-method-head button[aria-expanded="true"] > :global(svg) {
    transform: rotate(180deg);
  }
  .login-method-mark {
    display: grid;
    place-items: center;
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--admin-surface-2);
  }
  .login-method-name {
    display: grid;
    gap: 1px;
    min-width: 0;
  }
  .login-method-name strong {
    font-size: 14px;
  }
  .login-method-name small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .login-method-body {
    border-top: 1px solid var(--admin-border);
    background: color-mix(in srgb, var(--admin-bg) 45%, transparent);
  }
  .login-method-body > :global(.settings-card) {
    margin: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
  }
  @media (prefers-reduced-motion: reduce) {
    .login-method-head button > :global(svg) {
      transition: none;
    }
  }
</style>
