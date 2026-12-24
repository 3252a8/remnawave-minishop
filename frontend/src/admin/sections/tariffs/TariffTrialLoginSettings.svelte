<script lang="ts">
  import { Input } from "$components/ui/index.js";
  import { X } from "$components/ui/icons.js";
  import { AdminBadge, AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import {
    TRIAL_LOGIN_FIELDS,
    TRIAL_LOGIN_KEYS,
    TRIAL_LOGIN_METHODS,
    dirtyCount,
    inputValueForKey,
    isSettingDirty,
    trialLoginKey,
    type SettingsDirtyState,
  } from "$lib/admin/tariffSettings";
  import { settingsSearchTargetKey } from "$lib/admin/settingsSearchTarget";
  import type { SettingField } from "$lib/admin/stores/settingsStore";
  import type { TranslateFn } from "./tariffEditorTabUtils";

  type Props = {
    at: TranslateFn;
    settingsDirty: SettingsDirtyState;
    settingsFieldMap: Map<string, SettingField>;
    setSetting: (key: string, value: unknown) => void;
    resetSetting: (key: string) => void;
  };

  let { at, settingsDirty, settingsFieldMap, setSetting, resetSetting }: Props = $props();

  const target = settingsSearchTargetKey();
  let method = $state(
    TRIAL_LOGIN_METHODS.find((name) =>
      TRIAL_LOGIN_FIELDS.some(({ suffix }) => trialLoginKey(name, suffix) === target)
    ) ?? TRIAL_LOGIN_METHODS[0]
  );
  const changes = $derived(dirtyCount(TRIAL_LOGIN_KEYS, settingsDirty));
  const options = $derived(
    TRIAL_LOGIN_METHODS.map((value) => {
      const label = at(`settings_subsection_${value}`);
      const count = TRIAL_LOGIN_FIELDS.filter(
        ({ suffix }) =>
          inputValueForKey(trialLoginKey(value, suffix), settingsDirty, settingsFieldMap) !== ""
      ).length;
      return { value, label: count ? `${label} · ${count}/${TRIAL_LOGIN_FIELDS.length}` : label };
    })
  );
</script>

{#if settingsFieldMap.has(TRIAL_LOGIN_KEYS[0])}
  <section class={["admin-settings-field-group", { "is-dirty": changes > 0 }]}>
    <header class="admin-settings-field-group-head">
      <div class="admin-settings-field-group-head-copy">
        <strong>{at("tariffs_trial_login_title")}</strong>
        <small>{at("tariffs_trial_login_hint")}</small>
      </div>
      {#if changes}
        <AdminBadge variant="warning">{at("settings_dirty_count", { count: changes })}</AdminBadge>
      {/if}
    </header>
    <div class="admin-settings-field-group-body">
      <div class="admin-setting admin-trial-setting-row">
        <div class="admin-setting-meta">
          <strong>{at("tariffs_trial_login_method")}</strong>
        </div>
        <div class="admin-setting-control">
          <AdminSelect
            class="admin-setting-select"
            value={method}
            items={options}
            ariaLabel={at("tariffs_trial_login_method")}
            onValueChange={(value) => (method = value)}
          />
        </div>
      </div>
      {#each TRIAL_LOGIN_FIELDS as field (trialLoginKey(method, field.suffix))}
        {const key = $derived(trialLoginKey(method, field.suffix))}
        {const dirty = $derived(isSettingDirty(key, settingsDirty))}
        <div class={["admin-setting admin-trial-setting-row", { "is-dirty": dirty }]}>
          <div class="admin-setting-meta">
            <strong>
              {at(field.label)}
              {#if dirty}
                <AdminBadge variant="warning">{at("settings_badge_dirty")}</AdminBadge>
              {/if}
            </strong>
            <code>{key}</code>
          </div>
          <div class="admin-setting-control">
            <Input
              class="input"
              type="number"
              aria-label={at(field.label)}
              min={field.suffix === "DURATION_DAYS" ? 1 : 0}
              max={settingsFieldMap.get(key)?.max ?? undefined}
              step={field.step}
              placeholder={at("tariffs_trial_login_default")}
              value={inputValueForKey(key, settingsDirty, settingsFieldMap)}
              oninput={(event) => setSetting(key, (event.currentTarget as HTMLInputElement).value)}
            />
            {#if dirty}
              <AdminButton size="sm" variant="ghost" onclick={() => resetSetting(key)}>
                <X size={12} />
                {at("reset")}
              </AdminButton>
            {/if}
          </div>
        </div>
      {/each}
    </div>
  </section>
{/if}
