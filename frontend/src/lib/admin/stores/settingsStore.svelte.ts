import { adminErrorMessage } from "../errors.js";
import {
  buildAdminSettingsPath,
  unwrap,
  type ApiClient,
  type ApiResponseFor,
} from "../../webapp/publicApi";
import type { components } from "../../api/openapi.generated";
import { fetchAdminQuery, type AdminQueryClient } from "./adminQueryCache";
import { snapshotForPayload } from "./snapshotForPayload.svelte";
import { effectiveServerStatusProvider, isKumaStatusPageUrlValid } from "../serverStatusSettings";

type AdminErrorResponse = {
  ok?: false;
  error?: string;
  message?: string;
  detail?: string;
  errors?: Record<string, unknown>;
};
type AdminApi = <
  Path extends Parameters<ApiClient["api"]>[0],
  Options extends RequestInit | undefined = undefined,
>(
  path: Path,
  options?: Options
) => Promise<ApiResponseFor<Path, Options> | AdminErrorResponse>;
type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type SettingsPatchPayload = components["schemas"]["AdminSettingsPatchBody"];
export type RequiredChannelDiagnostics = NonNullable<
  components["schemas"]["AdminSettingsOut"]["required_channel_diagnostics"]
>;

export type SettingChoice = {
  value: string;
  label: string;
  i18n_label_key?: string;
};
export type SettingWebhookHint = {
  key: string;
  path: string;
  url?: string;
  hintI18nKey?: string;
  hintFallback?: string;
};
export type PaymentMethodOrderOption = {
  id: string;
  label: string;
  provider_id: string;
  provider_label: string;
  enabled: boolean;
  admin_only: boolean;
  known: boolean;
};
export type SettingField = {
  key: string;
  label: string;
  value?: unknown;
  default?: unknown;
  overridden?: boolean;
  value_source?: string | null;
  has_value?: boolean;
  /** What a reset returns to; a secret tells only whether `.env` has one. */
  env_value?: unknown;
  env_has_value?: boolean;
  /** The server does not follow this switch: `.env` forbids it. */
  inactive?: boolean;
  secret?: boolean;
  placeholder?: string;
  description?: string;
  type?: string;
  min?: number | null;
  max?: number | null;
  choices?: SettingChoice[];
  payment_method_options?: PaymentMethodOrderOption[];
  i18n_label_key?: string;
  i18n_description_key?: string;
  i18n_placeholder_key?: string;
  mutually_exclusive_key?: string;
  /** Integer amount in minor units of `currency`; the panel edits it in major units. */
  money_minor?: boolean;
  currency?: string | null;
  group?: string;
  display_group?: string;
  provider_id?: string;
  provider_info_url?: string;
  provider_label?: string;
  provider_logo_url?: string;
};
export type SettingsFieldGroup = {
  id: string;
  label?: string;
  i18nLabelKey?: string;
  fields: SettingField[];
  webhook?: SettingWebhookHint;
};
export type SettingsSection = {
  id: string;
  title?: string;
  fields: SettingField[];
};
export type SettingsDirtyEntry = {
  value: unknown;
  deleted: boolean;
};
export type SettingsDirtyState = Record<string, SettingsDirtyEntry>;
export type SettingsUpdates = Record<string, unknown>;
export type SettingsSavedPayload = {
  updates: SettingsUpdates;
  deletes: string[];
  deferFrontendReload?: boolean;
  reloadFrontend?: boolean;
};
export type SettingsState = {
  settingsSections: SettingsSection[];
  features: string[];
  /** True once the feature manifest has been loaded at least once. */
  featuresResolved: boolean;
  partnerEncryptionAvailable: boolean;
  requiredChannelDiagnostics: RequiredChannelDiagnostics | null;
  settingsLoading: boolean;
  settingsLoadError: string;
  settingsRetryAt: number | null;
  settingsDirty: SettingsDirtyState;
  settingsSaving: boolean;
  /** Pending changes owned by a section that writes its own contract. */
  extraDirtyCount: number;
};
type SettingsStoreOptions = {
  api: AdminApi;
  onToast: ToastFn;
  at: TranslateFn;
  queryClient?: AdminQueryClient | null;
};
type LoadSettingsOptions = { refresh?: boolean };
/** `only` saves these keys and leaves every other pending change pending. */
type SaveSettingsOptions = { only?: readonly string[] };
export type SettingsStore = SettingsState & {
  loadFeatures: () => Promise<void>;
  loadSettings: (options?: LoadSettingsOptions) => Promise<void>;
  /**
   * Lets a settings section that writes another contract (for example the
   * referral bonus matrix, which patches the tariff catalog) hang off the one
   * Save in the screen header instead of shipping a second Save button.
   * `discard` drops that section's draft when every change is undone at once.
   */
  registerExtraSaver: (saver: () => void | Promise<void>, discard?: () => void) => () => void;
  /** Notify separate editors before a successful settings save refreshes the screen. */
  registerSavedListener: (listener: (payload: SettingsSavedPayload) => void) => () => void;
  reportExtraDirty: (sectionId: string, count: number) => void;
  markDirty: (key: string, value: unknown, deleted?: boolean) => void;
  clearDirty: (key: string) => void;
  /** Drops every change that is not saved, those of separate editors too. */
  discardChanges: () => void;
  setFieldValue: (key: string, value: unknown) => void;
  resetField: (field: Pick<SettingField, "key" | "overridden">) => void;
  saveSettings: (
    onSettingsSaved?: (payload: SettingsSavedPayload) => void | Promise<void>,
    options?: SaveSettingsOptions
  ) => Promise<boolean>;
};

function isOkResponse<T extends { ok: true }>(response: T | AdminErrorResponse): response is T {
  return response.ok === true;
}

function normalizeSections(sections: unknown): SettingsSection[] {
  return Array.isArray(sections) ? (sections as SettingsSection[]) : [];
}

/** Keys the backend stored but could not apply to the running process. */
function notAppliedKeys(response: unknown): string[] {
  const value = (response as { not_applied?: unknown } | null)?.not_applied;
  return Array.isArray(value) ? value.map((key) => String(key)) : [];
}

const SETTINGS_QUERY_KEY = ["admin", "settings"] as const;

export function createSettingsStore({
  api,
  onToast,
  at,
  queryClient,
}: SettingsStoreOptions): SettingsStore {
  const state = $state<SettingsStore>({
    settingsSections: [],
    features: [],
    featuresResolved: false,
    partnerEncryptionAvailable: false,
    requiredChannelDiagnostics: null,
    settingsLoading: false,
    settingsLoadError: "",
    settingsRetryAt: null,
    settingsDirty: {},
    settingsSaving: false,
    extraDirtyCount: 0,
    loadFeatures,
    loadSettings,
    registerExtraSaver,
    registerSavedListener,
    reportExtraDirty,
    markDirty,
    clearDirty,
    discardChanges,
    setFieldValue,
    resetField,
    saveSettings,
  });

  // Plain collections, deliberately outside `$state`: they must not make the
  // effect that registers a saver depend on its own write.
  const extraSavers = new Map<() => void | Promise<void>, (() => void) | undefined>();
  const savedListeners = new Set<(payload: SettingsSavedPayload) => void>();
  const extraDirty = new Map<string, number>();

  function registerExtraSaver(saver: () => void | Promise<void>, discard?: () => void): () => void {
    extraSavers.set(saver, discard);
    return () => {
      extraSavers.delete(saver);
    };
  }

  function registerSavedListener(listener: (payload: SettingsSavedPayload) => void): () => void {
    savedListeners.add(listener);
    return () => {
      savedListeners.delete(listener);
    };
  }

  function reportExtraDirty(sectionId: string, count: number): void {
    if (count > 0) extraDirty.set(sectionId, count);
    else extraDirty.delete(sectionId);
    const total = [...extraDirty.values()].reduce((sum, value) => sum + value, 0);
    if (total !== state.extraDirtyCount) updateState((s) => ({ ...s, extraDirtyCount: total }));
  }

  function updateState(updater: (snapshot: SettingsStore) => SettingsStore): void {
    const next = updater(state);
    if (next === state) return;
    Object.assign(state, next);
  }

  async function loadFeatures(): Promise<void> {
    const data = await fetchAdminQuery({
      queryClient,
      queryKey: ["admin", "features"],
      queryFn: () =>
        api(
          `${buildAdminSettingsPath()}?features_only=1` as ReturnType<typeof buildAdminSettingsPath>
        ),
    });
    if (isOkResponse(data)) {
      const result = unwrap(data);
      updateState((s) => ({
        ...s,
        features: Array.isArray(result.features) ? result.features : [],
        featuresResolved: true,
        partnerEncryptionAvailable: Boolean(result.partner_encryption_available),
      }));
    }
  }

  let loadGeneration = 0;
  async function loadSettings({ refresh = false }: LoadSettingsOptions = {}): Promise<void> {
    const currentGeneration = ++loadGeneration;
    updateState((s) => ({
      ...s,
      settingsLoading: true,
      settingsLoadError: "",
      settingsRetryAt: null,
    }));
    try {
      const data = await fetchAdminQuery({
        queryClient,
        queryKey: SETTINGS_QUERY_KEY,
        queryFn: async () => {
          const response = await api(buildAdminSettingsPath());
          if (!isOkResponse(response)) throw response;
          return response;
        },
        refresh,
      });
      if (currentGeneration === loadGeneration) {
        const result = unwrap(data);
        updateState((s) => ({
          ...s,
          settingsSections: normalizeSections(result.sections),
          requiredChannelDiagnostics: result.required_channel_diagnostics ?? null,
          features: Array.isArray(result.features) ? result.features : [],
          featuresResolved: true,
          partnerEncryptionAvailable: Boolean(result.partner_encryption_available),
        }));
      }
    } catch (error) {
      if (currentGeneration !== loadGeneration) return;
      const response = error as {
        status?: number;
        payload?: { retry_after?: number; error?: string };
        retry_after?: number;
        error?: string;
      } | null;
      const payload = response?.payload ?? response;
      const seconds = Number(payload?.retry_after);
      const limited = response?.status === 429 || payload?.error === "rate_limited";
      state.settingsLoadError = limited
        ? at("settings_rate_limited", {}, "Too many requests to load settings.")
        : adminErrorMessage(error, at, at("settings_load_failed", {}, "Could not load settings."));
      state.settingsRetryAt =
        limited && Number.isFinite(seconds) && seconds > 0 ? Date.now() + seconds * 1000 : null;
    } finally {
      if (currentGeneration === loadGeneration) state.settingsLoading = false;
    }
  }

  function markDirty(key: string, value: unknown, deleted = false): void {
    updateState((s) => ({
      ...s,
      settingsDirty: { ...s.settingsDirty, [key]: { value, deleted } },
    }));
  }

  function clearDirty(key: string): void {
    updateState((s) => {
      const next = { ...s.settingsDirty };
      delete next[key];
      return { ...s, settingsDirty: next };
    });
  }

  function discardChanges(): void {
    updateState((s) => ({ ...s, settingsDirty: {} }));
    for (const discard of extraSavers.values()) discard?.();
  }

  function setFieldValue(key: string, value: unknown): void {
    updateState((s) => {
      const nextDirty = { ...s.settingsDirty };
      delete nextDirty[key];
      return {
        ...s,
        settingsDirty: nextDirty,
        settingsSections: (s.settingsSections || []).map((section) => ({
          ...section,
          fields: (section.fields || []).map((field) =>
            field.key === key
              ? { ...field, value, overridden: true, value_source: "database_override" }
              : field
          ),
        })),
      };
    });
  }

  function applySavedSettings(updates: SettingsUpdates, deletes: string[]): void {
    const deletedKeys = new Set(deletes);
    updateState((s) => ({
      ...s,
      settingsDirty: Object.fromEntries(
        Object.entries(s.settingsDirty).filter(([key, change]) => {
          // Typed while the request ran: it is not what was saved.
          const sent = deletedKeys.has(key)
            ? change.deleted
            : !change.deleted && JSON.stringify(updates[key]) === JSON.stringify(change.value);
          return !sent;
        })
      ),
      requiredChannelDiagnostics:
        Object.prototype.hasOwnProperty.call(updates, "REQUIRED_CHANNEL_ID") ||
        deletedKeys.has("REQUIRED_CHANNEL_ID")
          ? null
          : s.requiredChannelDiagnostics,
      // Do not briefly fall back to the old GET snapshot after PATCH succeeds.
      // The following GET remains the server reconciliation step, not the source
      // of the value displayed between a successful save and that response.
      settingsSections: (s.settingsSections || []).map((section) => ({
        ...section,
        fields: (section.fields || []).map((field) => {
          if (Object.prototype.hasOwnProperty.call(updates, field.key)) {
            return {
              ...field,
              value: updates[field.key],
              overridden: true,
              value_source: "database_override",
            };
          }
          if (deletedKeys.has(field.key)) {
            return {
              ...field,
              value: field.default ?? "",
              overridden: false,
              value_source: "environment",
            };
          }
          return field;
        }),
      })),
    }));
  }

  async function saveSettings(
    onSettingsSaved?: (payload: SettingsSavedPayload) => void | Promise<void>,
    { only }: SaveSettingsOptions = {}
  ): Promise<boolean> {
    const pending = snapshotForPayload(state.settingsDirty);
    const dirty = only
      ? Object.fromEntries(Object.entries(pending).filter(([key]) => only.includes(key)))
      : pending;
    const savers = only ? [] : [...extraSavers.keys()];
    if (!Object.keys(dirty).length && !savers.length) return true;
    const kumaField = state.settingsSections
      .flatMap((section) => section.fields)
      .find((field) => field.key === "SERVER_STATUS_KUMA_URL");
    const dirtyKumaUrl = dirty.SERVER_STATUS_KUMA_URL;
    const kumaUrl = dirtyKumaUrl && !dirtyKumaUrl.deleted ? dirtyKumaUrl.value : kumaField?.value;
    if (
      !only &&
      effectiveServerStatusProvider(state.settingsSections, dirty) === "uptime-kuma" &&
      !isKumaStatusPageUrlValid(kumaUrl)
    ) {
      onToast(
        at(
          "settings_server_status_kuma_url_invalid",
          {},
          "Enter the full Uptime Kuma status page URL, including /status/<slug>."
        )
      );
      return false;
    }

    updateState((s) => ({ ...s, settingsSaving: true }));
    try {
      for (const saver of savers) await saver();
      if (!Object.keys(dirty).length) return true;
      const updates: SettingsUpdates = {};
      const deletes: string[] = [];
      for (const [key, change] of Object.entries(dirty)) {
        if (change.deleted) deletes.push(key);
        else updates[key] = change.value;
      }
      const payload: SettingsPatchPayload = { updates, deletes };
      const res = await api(buildAdminSettingsPath(), {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (isOkResponse(res)) {
        // A key the running process could not apply is stored but inert until
        // a restart — saying "saved" would hide exactly that.
        const notApplied = notAppliedKeys(res);
        onToast(
          notApplied.length
            ? at(
                "settings_saved_not_applied",
                { keys: notApplied.join(", ") },
                `Saved, but these settings need a restart to take effect: ${notApplied.join(", ")}`
              )
            : at("settings_saved", {}, "Settings saved")
        );
        applySavedSettings(updates, deletes);
        for (const listener of savedListeners) listener({ updates, deletes });
        if (onSettingsSaved) await onSettingsSaved({ updates, deletes });
        await loadSettings({ refresh: true });
        return true;
      } else if (res?.errors) {
        const summary = Object.entries(res.errors)
          .map(([k, v]) => `${k}: ${adminErrorMessage(v, at, String(v))}`)
          .join("; ");
        onToast(at("settings_validation_errors", { errors: summary }, "Errors: {errors}"));
      } else {
        const message = adminErrorMessage(res, at);
        onToast(at("settings_save_error", { error: message }, message));
      }
      return false;
    } finally {
      updateState((s) => ({ ...s, settingsSaving: false }));
    }
  }

  function resetField(field: Pick<SettingField, "key" | "overridden">): void {
    if (field.overridden) {
      markDirty(field.key, "", true);
    } else {
      clearDirty(field.key);
    }
  }

  return state;
}
