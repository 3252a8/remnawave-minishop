import { normalizeDayTariff, parseDurationDays } from "../tariffPeriods";
import type { TariffAppearance } from "$lib/checkout/tariffAppearance.svelte";
import { shopTariffAppearance } from "$lib/checkout/previewTariffs";
import { adminErrorMessage } from "../errors.js";
import { copyTextToClipboard } from "../../webapp/clipboard.js";
import {
  buildAdminPanelInternalSquadsPath,
  buildAdminTariffReconciliationPath,
  buildAdminTariffsPath,
  buildAdminTariffsTributeCatalogPath,
  unwrap,
  type ApiClient,
} from "../../webapp/publicApi";
import { normalizeTributeCatalog, type TributeCatalog } from "../tributeCatalog";
import type { components } from "../../api/openapi.generated";
import {
  emptyTariffDraft,
  cloneCatalog,
  draftFromTariff,
  tariffFromDraft as tariffFromDraftFn,
  normalizeCurrencyKey,
  normalizeUuidList,
} from "../tariffDraft";
import { snapshotForPayload } from "./snapshotForPayload.svelte";

type AdminErrorResponse = { ok?: false; error?: string; message?: string; detail?: string };
type AdminApi = ApiClient["api"];
type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type TariffsSavePayload = components["schemas"]["TariffsSaveBody"];
export type Tariff = components["schemas"]["Tariff"];
export type TariffsCatalog = components["schemas"]["AdminTariffsCatalogOut"];
export type PanelSquad = {
  uuid: string;
  name: string;
};
export type ProviderCurrencySupport = components["schemas"]["ProviderCurrencySupportOut"];
export type TariffReconciliation = components["schemas"]["AdminTariffReconciliationOut"];
type TariffDraftRow = Record<string, unknown>;
export type TariffDraft = ReturnType<typeof emptyTariffDraft> & Record<string, unknown>;
export type DraftSquadField = "squadUuids" | "premiumSquadUuids";
export type DraftRowsField =
  "periodRows" | "topupRows" | "premiumTopupRows" | "trafficRows" | "hwidRows";
export type TariffEditorTab = "general" | "pricing" | "topup" | "premium" | "hwid";
export type TariffsState = {
  tariffsCatalog: TariffsCatalog;
  tariffsPath: string;
  botUsername: string;
  tariffsLoading: boolean;
  tariffsSaving: boolean;
  tariffEditorOpen: boolean;
  tariffEditingKey: string;
  tariffDeleteOpen: boolean;
  tariffDeleteTarget: Tariff | null;
  tariffDraft: TariffDraft;
  panelSquads: PanelSquad[];
  externalSquads: PanelSquad[];
  providerCurrencySupport: ProviderCurrencySupport[];
  userHwidDeviceLimit: number | null;
  panelSquadsLoading: boolean;
  selectedBaseSquad: string;
  selectedPremiumSquad: string;
  tariffEditorTab: TariffEditorTab;
  tributeCatalog: TributeCatalog | null;
  tributeCatalogLoading: boolean;
  tributeCatalogError: string;
  tariffReconciliation: TariffReconciliation | null;
  tariffReconciliationLoading: boolean;
  tariffReconciliationApplying: boolean;
};
type TariffsStoreOptions = {
  api: AdminApi;
  onTariffsSaved?: (catalog: TariffsCatalog) => void | Promise<void>;
  flash: ToastFn;
  at: TranslateFn;
};
export type TariffsStore = TariffsState & {
  updateState: (updates: Partial<TariffsState>) => void;
  loadTariffs: () => Promise<void>;
  loadPanelSquads: () => Promise<void>;
  loadTributeCatalog: () => Promise<void>;
  loadTariffReconciliation: () => Promise<void>;
  applyTariffReconciliation: () => Promise<void>;
  squadLabel: (uuid: string) => string;
  addSquadToDraft: (field: DraftSquadField, uuid: string) => void;
  removeSquadFromDraft: (field: DraftSquadField, uuid: string) => void;
  openCreateTariff: () => void;
  openEditTariff: (tariff: Tariff) => void;
  saveTariffDraft: () => Promise<void>;
  toggleTariffEnabled: (tariff: Tariff) => Promise<void>;
  moveTariff: (fromIndex: number, toIndex: number) => Promise<void>;
  setDefaultTariff: (key: string) => Promise<void>;
  setTariffAppearances: (looks: Readonly<Record<string, TariffAppearance>>) => Promise<boolean>;
  setReferralWelcomeBonusTariff: (key: string | null) => Promise<void>;
  setDefaultCurrency: (value: string) => Promise<void>;
  deleteTariff: () => Promise<void>;
  updateDraftField: (field: string, value: unknown) => void;
  updateDraftRow: (field: DraftRowsField, index: number, updates: TariffDraftRow) => void;
  addDraftRow: (field: DraftRowsField, row: TariffDraftRow) => void;
  removeDraftRow: (field: DraftRowsField, index: number) => void;
  moveDraftRow: (field: DraftRowsField, fromIndex: number, toIndex: number) => void;
  copyToClipboard: (text: string, successMessage: string) => Promise<void>;
};

function isOkResponse<T extends { ok: true }>(response: T | AdminErrorResponse): response is T {
  return response.ok === true;
}

function defaultCatalog(): TariffsCatalog {
  return {
    schema_version: 2,
    period_unit: "day",
    default_tariff: "",
    referral_welcome_bonus_tariff: null,
    default_currency: "rub",
    topup_packages_default: { rub: [], stars: [] },
    tariffs: [],
  };
}

function normalizeCatalog(catalog: unknown): TariffsCatalog {
  const normalized = cloneCatalog(catalog || defaultCatalog()) as TariffsCatalog;
  normalized.tariffs = normalized.tariffs.map((tariff) => normalizeDayTariff(tariff) as Tariff);
  normalized.schema_version = 2;
  normalized.period_unit = "day";
  return normalized;
}

function normalizePanelSquads(squads: unknown): PanelSquad[] {
  return Array.isArray(squads) ? (squads as PanelSquad[]) : [];
}

function normalizeProviderCurrencySupport(value: unknown): ProviderCurrencySupport[] {
  return Array.isArray(value) ? (value as ProviderCurrencySupport[]) : [];
}

function draftValue(draft: TariffDraft, field: string): unknown {
  return (draft as Record<string, unknown>)[field];
}

function draftArray(draft: TariffDraft, field: string): unknown[] {
  const value = draftValue(draft, field);
  return Array.isArray(value) ? value : [];
}

export function createTariffsStore({
  api,
  onTariffsSaved,
  flash,
  at,
}: TariffsStoreOptions): TariffsStore {
  const state = $state<TariffsStore>({
    tariffsCatalog: {
      schema_version: 2,
      period_unit: "day",
      default_tariff: "",
      referral_welcome_bonus_tariff: null,
      default_currency: "rub",
      topup_packages_default: { rub: [], stars: [] },
      tariffs: [],
    },
    tariffsPath: "",
    botUsername: "",
    tariffsLoading: false,
    tariffsSaving: false,
    tariffEditorOpen: false,
    tariffEditingKey: "",
    tariffDeleteOpen: false,
    tariffDeleteTarget: null,
    tariffDraft: emptyTariffDraft(),
    panelSquads: [],
    externalSquads: [],
    providerCurrencySupport: [],
    userHwidDeviceLimit: null,
    panelSquadsLoading: false,
    selectedBaseSquad: "",
    selectedPremiumSquad: "",
    tariffEditorTab: "general",
    tributeCatalog: null,
    tributeCatalogLoading: false,
    tributeCatalogError: "",
    tariffReconciliation: null,
    tariffReconciliationLoading: false,
    tariffReconciliationApplying: false,
    updateState,
    loadTariffs,
    loadPanelSquads,
    loadTributeCatalog,
    loadTariffReconciliation,
    applyTariffReconciliation,
    squadLabel,
    addSquadToDraft,
    removeSquadFromDraft,
    openCreateTariff,
    openEditTariff,
    saveTariffDraft,
    toggleTariffEnabled,
    moveTariff,
    setDefaultTariff,
    setTariffAppearances,
    setReferralWelcomeBonusTariff,
    setDefaultCurrency,
    deleteTariff,
    updateDraftField,
    updateDraftRow,
    addDraftRow,
    removeDraftRow,
    moveDraftRow,
    copyToClipboard,
  });

  const tariffFromDraft = (draft: TariffDraft, defaultCurrency = "rub"): Tariff =>
    tariffFromDraftFn(draft, defaultCurrency) as Tariff;

  function updateStore(updater: (snapshot: TariffsState) => TariffsState): void {
    const next = updater(state);
    if (next === state) return;
    Object.assign(state, next);
  }

  function readState(): TariffsState {
    return state;
  }

  async function loadTariffs(): Promise<void> {
    updateStore((s) => ({ ...s, tariffsLoading: true }));
    try {
      void loadPanelSquads();
      void loadTariffReconciliation();
      const data = await api(buildAdminTariffsPath());
      if (isOkResponse(data)) {
        const result = unwrap(data);
        updateStore((s) => ({
          ...s,
          tariffsCatalog: normalizeCatalog(result.catalog),
          tariffsPath: result.path || "",
          botUsername: result.bot_username || "",
          providerCurrencySupport: normalizeProviderCurrencySupport(
            result.provider_currency_support
          ),
          userHwidDeviceLimit:
            result.user_hwid_device_limit == null ? null : Number(result.user_hwid_device_limit),
        }));
      } else {
        flash(adminErrorMessage(data, at, at("load_failed", {}, "Failed to load data")));
      }
    } finally {
      updateStore((s) => ({ ...s, tariffsLoading: false }));
    }
  }

  async function loadPanelSquads(): Promise<void> {
    if (state.panelSquadsLoading) return;

    updateStore((s) => ({ ...s, panelSquadsLoading: true }));
    try {
      const [internal, external] = await Promise.allSettled([
        api(buildAdminPanelInternalSquadsPath()),
        api("/admin/panel/external-squads"),
      ]);
      if (external.status === "fulfilled" && isOkResponse(external.value)) {
        updateStore((s) => ({
          ...s,
          externalSquads: normalizePanelSquads(unwrap(external.value).squads),
        }));
      }
      const data = internal.status === "fulfilled" ? internal.value : null;
      if (data && isOkResponse(data)) {
        const result = unwrap(data);
        updateStore((s) => ({ ...s, panelSquads: normalizePanelSquads(result.squads) }));
      }
    } catch (_error) {
      void _error;
      updateStore((s) => ({ ...s, panelSquads: [] }));
    } finally {
      updateStore((s) => ({ ...s, panelSquadsLoading: false }));
    }
  }

  async function loadTariffReconciliation(): Promise<void> {
    if (state.tariffReconciliationLoading) return;
    updateStore((s) => ({ ...s, tariffReconciliationLoading: true }));
    try {
      const data = await api(buildAdminTariffReconciliationPath());
      if (isOkResponse(data)) {
        const result = unwrap(data);
        updateStore((s) => ({
          ...s,
          tariffReconciliation: result as TariffReconciliation,
        }));
      } else {
        updateStore((s) => ({ ...s, tariffReconciliation: null }));
      }
    } catch (_error) {
      void _error;
      updateStore((s) => ({ ...s, tariffReconciliation: null }));
    } finally {
      updateStore((s) => ({ ...s, tariffReconciliationLoading: false }));
    }
  }

  async function applyTariffReconciliation(): Promise<void> {
    if (state.tariffReconciliationApplying) return;
    updateStore((s) => ({ ...s, tariffReconciliationApplying: true }));
    try {
      const data = await api(buildAdminTariffReconciliationPath(), {
        method: "POST",
        body: JSON.stringify({ apply: true }),
      });
      if (isOkResponse(data)) {
        const result = unwrap(data);
        const appliedCount = Number(result.applied || 0);
        updateStore((s) => ({
          ...s,
          tariffReconciliation: result as TariffReconciliation,
        }));
        await loadTariffReconciliation();
        flash(
          at(
            "tariff_reconciliation_applied",
            { count: appliedCount },
            "Safe tariff bindings applied: {count}"
          )
        );
      } else {
        flash(
          adminErrorMessage(
            data,
            at,
            at("tariff_reconciliation_apply_failed", {}, "Failed to reconcile subscriptions")
          )
        );
      }
    } finally {
      updateStore((s) => ({ ...s, tariffReconciliationApplying: false }));
    }
  }

  /**
   * Read the Tribute Creator catalog on demand.
   *
   * It stays an explicit action: the lookup leaves the deployment for Tribute's
   * API, so it runs when an admin asks for it, not on every editor open.
   */
  async function loadTributeCatalog(): Promise<void> {
    if (state.tributeCatalogLoading) return;

    updateStore((s) => ({ ...s, tributeCatalogLoading: true, tributeCatalogError: "" }));
    try {
      const data = await api(buildAdminTariffsTributeCatalogPath());
      if (isOkResponse(data)) {
        const result = unwrap(data);
        updateStore((s) => ({ ...s, tributeCatalog: normalizeTributeCatalog(result) }));
      } else {
        const message = adminErrorMessage(
          data,
          at,
          at("tariff_tribute_catalog_failed", {}, "Failed to load the Tribute catalog")
        );
        updateStore((s) => ({ ...s, tributeCatalog: null, tributeCatalogError: message }));
      }
    } catch (error) {
      updateStore((s) => ({
        ...s,
        tributeCatalog: null,
        tributeCatalogError: adminErrorMessage(
          error,
          at,
          at("tariff_tribute_catalog_failed", {}, "Failed to load the Tribute catalog")
        ),
      }));
    } finally {
      updateStore((s) => ({ ...s, tributeCatalogLoading: false }));
    }
  }

  function squadLabel(uuid: string): string {
    const squad = state.panelSquads.find((item) => item.uuid === uuid);
    return squad ? `${squad.name} · ${uuid.slice(0, 8)}…` : uuid;
  }

  function addSquadToDraft(field: DraftSquadField, uuid: string): void {
    if (!uuid) return;
    updateStore((s) => {
      const current = normalizeUuidList(draftValue(s.tariffDraft, field));
      if (current.includes(uuid)) return s;
      return { ...s, tariffDraft: { ...s.tariffDraft, [field]: [...current, uuid] } };
    });
  }

  function removeSquadFromDraft(field: DraftSquadField, uuid: string): void {
    updateStore((s) => {
      return {
        ...s,
        tariffDraft: {
          ...s.tariffDraft,
          [field]: normalizeUuidList(draftValue(s.tariffDraft, field)).filter(
            (item: string) => item !== uuid
          ),
        },
      };
    });
  }

  async function persistTariffs(
    nextCatalog: TariffsCatalog,
    successText?: string
  ): Promise<boolean> {
    updateStore((s) => ({ ...s, tariffsSaving: true }));
    const currentPath = state.tariffsPath;

    try {
      const payload: TariffsSavePayload = {
        catalog: snapshotForPayload(normalizeCatalog(nextCatalog)),
      };
      // A 503 (panel_unavailable) or 500 (write_failed) is thrown, not returned.
      const res = await api(buildAdminTariffsPath(), {
        method: "PUT",
        body: JSON.stringify(payload),
      }).catch((error: unknown) => {
        flash(
          adminErrorMessage(error, at, at("tariffs_save_failed", {}, "Failed to save tariffs"))
        );
        return null;
      });
      if (!res) return false;
      if (isOkResponse(res)) {
        const result = unwrap(res);
        updateStore((s) => ({
          ...s,
          tariffsCatalog: normalizeCatalog(result.catalog),
          tariffsPath: result.path || currentPath,
          botUsername: result.bot_username || "",
          providerCurrencySupport: normalizeProviderCurrencySupport(
            result.provider_currency_support || s.providerCurrencySupport || []
          ),
          tariffEditorOpen: false,
          tariffDeleteOpen: false,
          tariffDeleteTarget: null,
        }));
        if (onTariffsSaved) await onTariffsSaved(normalizeCatalog(result.catalog));
        await loadTariffReconciliation();
        flash(successText || at("tariffs_saved", {}, "Tariffs saved"));
        return true;
      }
      flash(adminErrorMessage(res, at, at("tariffs_save_failed", {}, "Failed to save tariffs")));
      return false;
    } finally {
      updateStore((s) => ({ ...s, tariffsSaving: false }));
    }
  }

  function openCreateTariff(): void {
    updateStore((s) => ({
      ...s,
      tariffEditingKey: "",
      tariffDraft: {
        ...(emptyTariffDraft() as TariffDraft),
        defaultCurrency: s.tariffsCatalog.default_currency || "rub",
      },
      tariffEditorTab: "general",
      selectedBaseSquad: "",
      selectedPremiumSquad: "",
      tariffEditorOpen: true,
    }));
  }

  function openEditTariff(tariff: Tariff): void {
    updateStore((s) => ({
      ...s,
      tariffEditingKey: tariff.key,
      tariffDraft: draftFromTariff(
        tariff,
        s.tariffsCatalog.default_currency || "rub"
      ) as TariffDraft,
      tariffEditorTab: "general",
      selectedBaseSquad: "",
      selectedPremiumSquad: "",
      tariffEditorOpen: true,
    }));
  }

  async function saveTariffDraft(): Promise<void> {
    const s = readState();
    const catalog = snapshotForPayload(s.tariffsCatalog);
    const draft = snapshotForPayload(s.tariffDraft);
    if (
      draft.billing_model === "period" &&
      (draft.periodRows.some((row) => parseDurationDays(row.duration_days) === null) ||
        new Set(draft.periodRows.map((row) => Number(row.duration_days))).size !==
          draft.periodRows.length)
    ) {
      flash(at("tariff_error_period_days", {}, "Enter unique positive whole-day periods."));
      return;
    }
    const tariff = tariffFromDraft(draft, catalog.default_currency || "rub");
    if (!tariff.key) {
      flash(at("tariff_error_key_required", {}, "Enter a tariff key"));
      return;
    }
    const existing = (catalog.tariffs || []).find(
      (item) => item.key === tariff.key && item.key !== s.tariffEditingKey
    );
    if (existing) {
      flash(at("tariff_error_key_exists", {}, "A tariff with this key already exists"));
      return;
    }
    const baseSquads = new Set(normalizeUuidList(tariff.squad_uuids));
    const overlappingSquads = normalizeUuidList(tariff.premium_squad_uuids).filter((uuid) =>
      baseSquads.has(uuid)
    );
    if (overlappingSquads.length) {
      flash(
        at(
          "tariff_error_squad_overlap",
          { squads: overlappingSquads.join(", ") },
          "Base and premium squads must be different: {squads}"
        )
      );
      return;
    }
    if (s.tariffEditingKey && s.tariffEditingKey !== tariff.key) {
      const legacyKeys = normalizeUuidList(tariff.legacy_keys).filter((key) => key !== tariff.key);
      tariff.legacy_keys = [...new Set([...legacyKeys, s.tariffEditingKey])];
    }
    const current = catalog.tariffs || [];
    const tariffs = s.tariffEditingKey
      ? current.map((item) => (item.key === s.tariffEditingKey ? tariff : item))
      : [...current, tariff];
    const enabledKeys = tariffs.filter((item) => item.enabled !== false).map((item) => item.key);
    if (!enabledKeys.length) {
      flash(at("tariff_error_min_enabled", {}, "At least one tariff must be enabled"));
      return;
    }
    const currentDefault =
      catalog.default_tariff === s.tariffEditingKey ? tariff.key : catalog.default_tariff;
    const defaultTariff = enabledKeys.includes(currentDefault) ? currentDefault : enabledKeys[0];
    const currentWelcomeTariff =
      catalog.referral_welcome_bonus_tariff === s.tariffEditingKey
        ? tariff.key
        : catalog.referral_welcome_bonus_tariff;
    const welcomeTariff =
      currentWelcomeTariff &&
      tariffs.some(
        (item) =>
          item.key === currentWelcomeTariff &&
          item.enabled !== false &&
          item.billing_model === "period"
      )
        ? currentWelcomeTariff
        : null;
    await persistTariffs(
      {
        ...cloneCatalog(catalog),
        default_tariff: defaultTariff,
        referral_welcome_bonus_tariff: welcomeTariff,
        tariffs,
      },
      at("tariff_saved", {}, "Tariff saved")
    );
  }

  async function toggleTariffEnabled(tariff: Tariff): Promise<void> {
    const s = readState();
    const catalog = snapshotForPayload(s.tariffsCatalog);
    const tariffs = (catalog.tariffs || []).map((item) =>
      item.key === tariff.key ? { ...item, enabled: item.enabled === false } : item
    );
    const enabledKeys = tariffs.filter((item) => item.enabled !== false).map((item) => item.key);
    if (!enabledKeys.length) {
      flash(at("tariff_error_min_enabled", {}, "At least one tariff must be enabled"));
      return;
    }
    const defaultTariff = enabledKeys.includes(catalog.default_tariff)
      ? catalog.default_tariff
      : enabledKeys[0];
    const welcomeTariff =
      catalog.referral_welcome_bonus_tariff &&
      tariffs.some(
        (item) =>
          item.key === catalog.referral_welcome_bonus_tariff &&
          item.enabled !== false &&
          item.billing_model === "period"
      )
        ? catalog.referral_welcome_bonus_tariff
        : null;
    await persistTariffs(
      {
        ...cloneCatalog(catalog),
        default_tariff: defaultTariff,
        referral_welcome_bonus_tariff: welcomeTariff,
        tariffs,
      },
      at("tariff_status_updated", {}, "Tariff status updated")
    );
  }

  async function moveTariff(fromIndex: number, toIndex: number): Promise<void> {
    const s = readState();
    if (s.tariffsSaving) return;
    const catalog = snapshotForPayload(s.tariffsCatalog);
    const tariffs = [...(catalog.tariffs || [])];
    if (
      fromIndex === toIndex ||
      fromIndex < 0 ||
      toIndex < 0 ||
      fromIndex >= tariffs.length ||
      toIndex >= tariffs.length
    ) {
      return;
    }
    const [moved] = tariffs.splice(fromIndex, 1);
    tariffs.splice(toIndex, 0, moved);
    await persistTariffs(
      { ...cloneCatalog(catalog), tariffs },
      at("tariff_order_updated", {}, "Tariff order updated")
    );
  }

  /**
   * Gives tariffs their look (`appearance`): what a template kept for them moves to the
   * tariffs, over what they had. A tariff not in the catalogue is left out; true when
   * the catalogue was saved.
   */
  async function setTariffAppearances(
    looks: Readonly<Record<string, TariffAppearance>>
  ): Promise<boolean> {
    const s = readState();
    const catalog = cloneCatalog(snapshotForPayload(s.tariffsCatalog));
    catalog.tariffs = catalog.tariffs.map((tariff) => {
      if (!looks[tariff.key]) return tariff;
      const look = { ...shopTariffAppearance(tariff), ...looks[tariff.key] };
      const label = Object.entries(look.label || {}).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string"
      );
      return {
        ...tariff,
        appearance: {
          accent: look.accent ?? null,
          picture: look.picture ?? null,
          figure: look.figure ?? null,
          label: label.length ? Object.fromEntries(label) : null,
          corner: look.corner ?? null,
        },
      };
    });
    return persistTariffs(catalog, at("tariff_appearance_moved", {}, "Tariff looks moved"));
  }

  async function setDefaultTariff(key: string): Promise<void> {
    const s = readState();
    const catalog = snapshotForPayload(s.tariffsCatalog);
    if (!key || key === catalog.default_tariff) return;
    await persistTariffs(
      { ...cloneCatalog(catalog), default_tariff: key },
      at("tariff_default_updated", {}, "Default tariff updated")
    );
  }

  async function setReferralWelcomeBonusTariff(key: string | null): Promise<void> {
    const s = readState();
    const catalog = snapshotForPayload(s.tariffsCatalog);
    const normalizedKey = String(key || "").trim() || null;
    if (normalizedKey === (catalog.referral_welcome_bonus_tariff || null)) return;
    await persistTariffs(
      { ...cloneCatalog(catalog), referral_welcome_bonus_tariff: normalizedKey },
      at("tariff_referral_welcome_updated", {}, "Welcome bonus tariff updated")
    );
  }

  async function setDefaultCurrency(value: string): Promise<void> {
    const currency = normalizeCurrencyKey(value || "rub") as string;
    if (!currency || currency === "stars") {
      flash(at("tariff_currency_invalid", {}, "Specify a fiat or cryptocurrency, but not Stars"));
      return;
    }
    const s = readState();
    const catalog = snapshotForPayload(s.tariffsCatalog);
    if (currency === normalizeCurrencyKey(catalog.default_currency || "rub")) return;
    await persistTariffs(
      { ...cloneCatalog(catalog), default_currency: currency },
      at("tariff_currency_updated", {}, "Payment currency updated")
    );
  }

  async function deleteTariff(): Promise<void> {
    const s = readState();
    const target = s.tariffDeleteTarget;
    if (!target) return;
    const catalog = snapshotForPayload(s.tariffsCatalog);
    const tariffs = (catalog.tariffs || []).filter((item) => item.key !== target.key);
    const enabledKeys = tariffs.filter((item) => item.enabled !== false).map((item) => item.key);
    if (!enabledKeys.length) {
      flash(at("tariff_error_delete_last_enabled", {}, "Cannot delete the last enabled tariff"));
      return;
    }
    const defaultTariff = enabledKeys.includes(catalog.default_tariff)
      ? catalog.default_tariff
      : enabledKeys[0];
    const welcomeTariff =
      catalog.referral_welcome_bonus_tariff === target.key
        ? null
        : catalog.referral_welcome_bonus_tariff || null;
    await persistTariffs(
      {
        ...cloneCatalog(catalog),
        default_tariff: defaultTariff,
        referral_welcome_bonus_tariff: welcomeTariff,
        tariffs,
      },
      at("tariff_deleted", {}, "Tariff deleted")
    );
  }

  async function copyToClipboard(text: string, successMessage: string): Promise<void> {
    if (!text) return;
    await copyTextToClipboard(text);
    flash(successMessage);
  }

  function updateDraftField(field: string, value: unknown): void {
    updateStore((s) => ({ ...s, tariffDraft: { ...s.tariffDraft, [field]: value } }));
  }

  function updateDraftRow(field: DraftRowsField, index: number, updates: TariffDraftRow): void {
    updateStore((s) => {
      const rows = [...draftArray(s.tariffDraft, field)];
      if (index < 0 || index >= rows.length) return s;
      rows[index] = { ...(rows[index] as TariffDraftRow), ...updates };
      return { ...s, tariffDraft: { ...s.tariffDraft, [field]: rows } };
    });
  }

  function addDraftRow(field: DraftRowsField, row: TariffDraftRow): void {
    updateStore((s) => ({
      ...s,
      tariffDraft: { ...s.tariffDraft, [field]: [...draftArray(s.tariffDraft, field), row] },
    }));
  }

  function removeDraftRow(field: DraftRowsField, index: number): void {
    updateStore((s) => ({
      ...s,
      tariffDraft: {
        ...s.tariffDraft,
        [field]: draftArray(s.tariffDraft, field).filter((_, idx) => idx !== index),
      },
    }));
  }

  function moveDraftRow(field: DraftRowsField, fromIndex: number, toIndex: number): void {
    updateStore((s) => {
      const rows = [...draftArray(s.tariffDraft, field)];
      if (
        fromIndex === toIndex ||
        fromIndex < 0 ||
        toIndex < 0 ||
        fromIndex >= rows.length ||
        toIndex >= rows.length
      ) {
        return s;
      }
      const [moved] = rows.splice(fromIndex, 1);
      rows.splice(toIndex, 0, moved);
      return { ...s, tariffDraft: { ...s.tariffDraft, [field]: rows } };
    });
  }

  function updateState(updates: Partial<TariffsState>): void {
    if (!Object.keys(updates).length) return;
    updateStore((s) => ({ ...s, ...updates }));
  }

  return state;
}
