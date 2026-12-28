<script lang="ts">
  import { getSettingsStore } from "$lib/admin/context";
  import { reloadsFrontend } from "$lib/admin/saveAppearance";
  import type { SettingsSavedPayload } from "$lib/admin/stores/settingsStore";
  import type { Translate } from "$lib/webapp/types";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { ChevronDown, Save, Sliders } from "$components/ui/icons.js";
  import { Switch } from "$components/ui/primitives.js";

  // «Settings and logo», the first group of the page: the shop's behaviour that belongs
  // to no theme, and the way to the logo. What a theme decides — the compact home, the
  // list of referral bonuses, the logo's size — is in the theme editor.
  let {
    at,
    open = $bindable(false),
    onlogo,
    onSettingsSaved,
  }: {
    at: Translate;
    open?: boolean;
    /** Opens the theme editor at the logo. */
    onlogo: () => void;
    onSettingsSaved: (payload: SettingsSavedPayload) => void | Promise<void>;
  } = $props();

  const settings = getSettingsStore();
  const SWITCHES = [
    {
      key: "WEBAPP_USER_THEME_MODE_ENABLED",
      text: "webapp_user_theme_mode_enabled",
      fallback: true,
    },
    {
      key: "WEBAPP_COMPACT_LOGIN_ENABLED",
      text: "webapp_compact_login_enabled",
      fallback: true,
    },
    {
      key: "WEBAPP_ADMIN_THEME_EFFECTS_ENABLED",
      text: "webapp_admin_theme_effects_enabled",
      fallback: false,
    },
  ];
  const fields = $derived(
    new Map(
      settings.settingsSections.flatMap((section) =>
        section.fields.map((field) => [field.key, field] as const)
      )
    )
  );
  function enabled(key: string, fallback: boolean): boolean {
    const dirty = settings.settingsDirty[key];
    const value = dirty && !dirty.deleted ? dirty.value : (fields.get(key)?.value ?? fallback);
    return typeof value === "string"
      ? ["1", "true", "yes", "on"].includes(value.trim().toLowerCase())
      : Boolean(value);
  }
  function set(key: string, fallback: boolean, on: boolean) {
    // Back to the saved value: nothing left to save.
    if (Boolean(fields.get(key)?.value ?? fallback) === on) settings.clearDirty(key);
    else settings.markDirty(key, on);
  }
  const changed = $derived(
    SWITCHES.map(({ key }) => key).filter((key) => settings.settingsDirty[key])
  );
  async function save() {
    const keys = changed;
    let saved: SettingsSavedPayload = { updates: {}, deletes: [] };
    if (await settings.saveSettings((payload) => void (saved = payload), { only: keys }))
      await onSettingsSaved({ ...saved, reloadFrontend: reloadsFrontend(keys) });
  }
</script>

<section class="appearance-general" id="appearance-settings" tabindex="-1">
  <button type="button" class="trigger" aria-expanded={open} onclick={() => (open = !open)}>
    <span>
      <strong>{at("appearance_nav_general")}</strong>
      <small>{at("appearance_preferences_sub")}</small>
    </span>
    <ChevronDown size={17} aria-hidden="true" />
  </button>
  {#if open}
    <div class="rows">
      {#each SWITCHES as { key, text, fallback } (key)}
        {const label = $derived(at(`settings_field_${text}_label`))}
        <div class="appearance-theme-mode-setting" data-settings-anchor={`settings-field:${key}`}>
          <div class="appearance-theme-mode-copy">
            <strong>{label}</strong>
            <small>{at(`settings_field_${text}_description`)}</small>
          </div>
          <div class="admin-setting-switch">
            <Switch.Root
              aria-label={label}
              checked={enabled(key, fallback)}
              onCheckedChange={(on) => set(key, fallback, on)}
              disabled={settings.settingsSaving}
              class="admin-switch-root"
            >
              <Switch.Thumb class="admin-switch-thumb" />
            </Switch.Root>
          </div>
        </div>
      {/each}
      <div class="appearance-theme-mode-setting">
        <div class="appearance-theme-mode-copy">
          <strong>{at("theme_builder_logo")}</strong>
          <small>{at("appearance_logo_place")}</small>
        </div>
        <AdminButton size="sm" data-open-logo onclick={onlogo}
          ><Sliders size={14} />{at("theme_builder_tune")}</AdminButton
        >
      </div>
      <div class="save">
        <AdminButton
          size="sm"
          variant="primary"
          disabled={!changed.length || settings.settingsSaving}
          onclick={() => void save()}><Save size={14} />{at("btn_save")}</AdminButton
        >
      </div>
    </div>
  {/if}
</section>

<style>
  .appearance-general {
    display: grid;
    padding: 16px;
    border: 1px solid var(--admin-border);
    border-radius: 13px;
    background: var(--admin-surface);
  }
  .trigger {
    display: flex;
    width: 100%;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 2px;
    border: 0;
    background: transparent;
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .trigger > span {
    display: grid;
    gap: 4px;
  }
  .trigger small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .trigger[aria-expanded="true"] > :global(svg) {
    transform: rotate(180deg);
  }
  .rows {
    display: grid;
    gap: 12px;
    padding-top: 16px;
  }
  .save {
    display: flex;
    justify-content: flex-end;
  }
</style>
