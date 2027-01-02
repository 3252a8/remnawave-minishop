<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { Checkbox } from "$components/ui/index.js";
  import { ChevronDown, RotateCcw, Undo2 } from "$components/ui/icons.js";
  import {
    isLoginWide,
    LOGIN_WIDE_FOLD as FOLD,
    loginWideKey,
    missingLogin,
    offeredLogins,
    type LoginMethod,
  } from "$lib/admin/settingsLogin";
  import { settingsFieldAnchorKey } from "$lib/admin/settingsSections";
  import LoginMethodIcon from "./LoginMethodIcon.svelte";
  import { getSettingsPage } from "./settingsPage.svelte";

  // The ways to sign in that keep their wide button while the rest become icons. Folded, it is
  // one line that names them, however many ways the shop has; the list opens under it. A method
  // that is off has no button to widen: it is here only when the search leads to it or its
  // change waits for Save, and it says that it is off.
  let { methods }: { methods: readonly LoginMethod[] } = $props();

  /** More names than this make the line a list: the rest are counted. */
  const NAMED = 3;

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  const open = $derived(page.isOpen(FOLD));
  const compact = $derived(Boolean(tools.effective("WEBAPP_COMPACT_LOGIN_ENABLED")));
  const offered = $derived(offeredLogins(tools));
  /** The only way to sign in is wide on any look: `authButtons`. */
  const works = $derived(compact && offered.length > 1);
  /** The search marks a setting for a moment: what it has led to stays. */
  let found = $state("");
  $effect(() => {
    if (isLoginWide(page.highlighted)) found = page.highlighted;
  });
  const choices = $derived(
    methods.flatMap((method) => {
      const key = loginWideKey(method.id);
      const field = tools.field(key);
      const missing = missingLogin(method, tools);
      const on = !missing || missing === "settings_login_not_ready";
      const shown = on || tools.dirty(key) || found === key;
      const name = at(`settings_subsection_${method.id}`, {}, method.id);
      return field && shown ? [{ id: method.id, key, field, name, missing }] : [];
    })
  );
  const changed = $derived(choices.filter(({ key }) => tools.dirty(key)).length);
  /** The sign-in screen as it will be: a method that is not set up is not on it. */
  const summary = $derived.by(() => {
    if (!offered.length) return at("settings_preview_no_login");
    if (!works) return at(`settings_login_wide_${compact ? "single" : "off"}`);
    const names = choices
      .filter(({ id, field }) => offered.includes(id) && tools.value(field))
      .map(({ name }) => name);
    if (!names.length) return at("settings_login_wide_none");
    if (names.length === offered.length) return at("settings_login_wide_all");
    if (names.length <= NAMED + 1) return names.join(", ");
    return at("settings_login_wide_more", {
      names: names.slice(0, NAMED).join(", "),
      count: names.length - NAMED,
    });
  });
</script>

{#if choices.length}
  <div class="login-wide" data-settings-block={FOLD} tabindex="-1">
    <button
      type="button"
      class="login-wide-line"
      aria-expanded={open}
      aria-controls={open ? `settings-${FOLD}` : undefined}
      onclick={() => page.toggle(FOLD)}
    >
      <span class="login-wide-words"
        ><strong>{at("settings_login_wide")}</strong><small
          class={{ "is-line": open && works }}
          data-login-wide-summary>{summary}</small
        ></span
      >
      {#if changed && !open}<small class="login-wide-changed"
          >{at("settings_changed_count", { count: changed })}</small
        >{/if}
      <ChevronDown size={18} aria-hidden="true" />
    </button>
    {#if open}
      <div
        id={`settings-${FOLD}`}
        class="login-wide-body"
        role="group"
        aria-label={at("settings_login_wide")}
        aria-describedby={works ? `settings-${FOLD}-hint` : undefined}
      >
        {#if works}<p id={`settings-${FOLD}-hint`}>{at("settings_login_wide_hint")}</p>{/if}
        <div class={["login-wide-choices", { "with-keys": page.showKeys }]}>
          {#each choices as { id: method, key, field, name, missing } (key)}
            {const change = $derived(tools.dirty(key))}
            {const status = $derived(`settings-${FOLD}-${method}`)}
            {const back = $derived(
              at(change ? "settings_undo_named" : "settings_as_env_named", {
                name: tools.label(field),
              })
            )}
            <div
              class={["login-wide-choice", { "is-search-highlighted": page.highlighted === key }]}
              data-settings-anchor={settingsFieldAnchorKey(key)}
              tabindex="-1"
            >
              <label>
                <Checkbox
                  checked={Boolean(tools.value(field))}
                  disabled={!works}
                  ariaLabel={tools.label(field)}
                  aria-describedby={missing ? status : undefined}
                  onCheckedChange={(checked) => tools.setBool(field, checked)}
                />
                <LoginMethodIcon id={method} size={18} />
                <span class="login-wide-name"
                  >{name}{#if missing}<small
                      id={status}
                      class={{ "is-warning": missing !== "disabled" }}
                      >{at(
                        missing === "settings_login_not_ready"
                          ? "settings_login_wide_unready"
                          : missing
                      )}</small
                    >{/if}{#if page.showKeys}<span class="setting-line-key"
                      ><code>{key}</code> · {tools.source(field)}</span
                    >{/if}</span
                >
              </label>
              {#if change || tools.overridden(field)}
                <AdminButton
                  size="icon"
                  variant="ghost"
                  class="login-wide-back"
                  data-setting-back={change ? "undo" : "env"}
                  title={at(change ? "settings_undo_hint" : "settings_as_env_hint")}
                  aria-label={back}
                  onclick={() => (change ? tools.undo(field) : tools.reset(field))}
                  >{#if change}<Undo2 size={14} />{:else}<RotateCcw size={13} />{/if}</AdminButton
                >
              {/if}
            </div>
          {/each}
        </div>
      </div>
    {/if}
  </div>
{/if}

<style>
  .login-wide {
    border-top: 1px solid var(--admin-border);
  }
  .login-wide-line {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    align-items: center;
    gap: 4px 14px;
    width: 100%;
    min-height: 60px;
    padding: 11px 18px;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .login-wide-line:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: -3px;
    border-radius: 12px;
  }
  .login-wide-words {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  .login-wide-words strong {
    font-size: 14px;
  }
  .login-wide-words small {
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.4;
  }
  /* Open, the line keeps its height: a choice does not move the list under the finger. */
  .login-wide-words small.is-line {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .login-wide-changed {
    color: color-mix(in srgb, var(--accent) 70%, var(--admin-text));
    font-size: 13px;
  }
  .login-wide-line > :global(svg) {
    grid-column: -2;
    color: var(--admin-muted);
    transition: transform 160ms ease;
  }
  .login-wide-line[aria-expanded="true"] > :global(svg) {
    transform: rotate(180deg);
  }
  .login-wide-body {
    display: grid;
    gap: 8px;
    padding: 12px 18px;
    border-top: 1px solid var(--admin-border);
    background: var(--admin-surface-2);
  }
  .login-wide-body p {
    margin: 0;
    color: var(--admin-muted);
    font-size: 12.5px;
    line-height: 1.4;
  }
  /* As many columns as fit, one on a phone: the list grows down, not aside. */
  .login-wide-choices {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(240px, 100%), 1fr));
    align-items: center;
    gap: 2px 12px;
    min-width: 0;
    margin-inline: -8px;
  }
  .login-wide-choices.with-keys {
    grid-template-columns: repeat(auto-fill, minmax(min(340px, 100%), 1fr));
    gap: 8px 12px;
  }
  /* The way back has its place from the start: a choice does not move the next ones. */
  .login-wide-choice {
    position: relative;
    min-width: 0;
    padding: 0 40px 0 8px;
    border-radius: 8px;
  }
  label {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    min-height: 36px;
    font-size: 13.5px;
    cursor: pointer;
  }
  label > :global(svg) {
    flex: none;
  }
  label:has(:global(:disabled)) {
    color: var(--admin-muted);
    cursor: default;
  }
  .login-wide-name {
    display: grid;
    min-width: 0;
  }
  .login-wide-name small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .login-wide-name small.is-warning {
    color: var(--warning-text);
  }
  .login-wide-choice :global(.login-wide-back.admin-btn.admin-btn-icon) {
    position: absolute;
    top: 50%;
    right: 6px;
    width: 28px;
    min-width: 28px;
    height: 28px;
    min-height: 28px;
    color: var(--admin-muted);
    translate: 0 -50%;
  }
  @media (max-width: 480px) {
    .login-wide-line {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .login-wide-changed {
      grid-area: 2 / 1;
    }
    .login-wide-line > :global(svg) {
      grid-row: 1 / span 2;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .login-wide-line > :global(svg) {
      transition: none;
    }
  }
</style>
